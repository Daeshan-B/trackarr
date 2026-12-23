import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type Permission, type User, type UserForm } from "../api";
import { errorMessage } from "../messages";
import { PERMISSIONS, nameOf, useUser } from "../auth";
import { formatDateTime } from "../format";
import ConfirmDialog from "./ConfirmDialog";
import { PlusIcon } from "./Icons";
import { Alert, Panel } from "./ui";

const EMPTY: UserForm = {
  username: "",
  display_name: "",
  password: "",
  is_admin: false,
  permissions: ["request"],
};

function access(user: User): string {
  if (user.is_admin) return "Admin";
  const labels = PERMISSIONS.filter((item) => user.permissions.includes(item.key)).map(
    (item) => item.label,
  );
  return labels.join(", ") || "View only";
}

/** Adds, edits and deletes accounts. */
export default function UsersPanel({ onSelfChanged }: { onSelfChanged: (user: User) => void }) {
  const me = useUser();
  const [users, setUsers] = useState<User[] | null>(null);
  // ``null`` closes the form; a form without ``id`` creates a user.
  const [form, setForm] = useState<(UserForm & { id?: number }) | null>(null);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState<User | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setUsers(await api.users());
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);
  const cancelDelete = useCallback(() => setDeleting(null), []);

  useEffect(() => {
    load();
  }, [load]);

  function open(next: UserForm & { id?: number }) {
    setForm(next);
    setError(null);
    setNotice(null);
  }

  function toggle(permission: Permission, on: boolean) {
    if (!form) return;
    setForm({
      ...form,
      permissions: on
        ? [...form.permissions, permission]
        : form.permissions.filter((item) => item !== permission),
    });
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    const { id, ...values } = form;
    setSaving(true);
    setError(null);
    try {
      const saved = id ? await api.updateUser(id, values) : await api.createUser(values);
      setForm(null);
      setNotice(
        id
          ? `Saved ${nameOf(saved)}.`
          : `Created ${nameOf(saved)}. They choose their own login the first time they sign in.`,
      );
      if (saved.id === me.id) onSelfChanged(saved);
      else await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function confirmDelete() {
    if (!deleting) return;
    const user = deleting;
    setDeleting(null);
    setError(null);
    setNotice(null);
    try {
      await api.deleteUser(user.id);
      setNotice(`Deleted ${nameOf(user)}.`);
      if (form?.id === user.id) setForm(null);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <>
      {error && <Alert kind="error">{error}</Alert>}
      {notice && <Alert kind="success">{notice}</Alert>}

      {form && (
        <Panel title={form.id ? "Edit user" : "New user"}>
          <form className="form-grid" onSubmit={save}>
            <label className="field">
              <span className="field-label">Username</span>
              <input
                type="text"
                autoComplete="off"
                autoCapitalize="none"
                maxLength={64}
                required
                value={form.username}
                onChange={(event) => setForm({ ...form, username: event.target.value })}
              />
            </label>
            <label className="field">
              <span className="field-label">Display name (optional)</span>
              <input
                type="text"
                autoComplete="off"
                maxLength={64}
                placeholder="First name"
                value={form.display_name}
                onChange={(event) => setForm({ ...form, display_name: event.target.value })}
              />
            </label>
            {form.id !== me.id && (
              <label className="field">
                <span className="field-label">
                  {form.id ? "Reset password (optional)" : "Temporary password"}
                </span>
                <input
                  type="text"
                  autoComplete="off"
                  minLength={8}
                  required={!form.id}
                  value={form.password}
                  onChange={(event) => setForm({ ...form, password: event.target.value })}
                />
              </label>
            )}
            <fieldset className="field-wide permission-list">
              <legend className="field-label">Permissions</legend>
              <p className="field-hint">Everyone can view the library and downloads.</p>
              <label>
                <input
                  type="checkbox"
                  checked={form.is_admin}
                  onChange={(event) => setForm({ ...form, is_admin: event.target.checked })}
                />
                <span>
                  Admin <span className="muted">Everything, including users and the database</span>
                </span>
              </label>
              {PERMISSIONS.map((item) => (
                <label key={item.key}>
                  <input
                    type="checkbox"
                    disabled={form.is_admin}
                    checked={form.is_admin || form.permissions.includes(item.key)}
                    onChange={(event) => toggle(item.key, event.target.checked)}
                  />
                  <span>
                    {item.label} <span className="muted">{item.hint}</span>
                  </span>
                </label>
              ))}
            </fieldset>
            <div className="form-actions">
              <button type="button" className="btn" onClick={() => setForm(null)}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? "Saving…" : form.id ? "Save user" : "Create user"}
              </button>
            </div>
          </form>
        </Panel>
      )}

      <Panel
        title="Users"
        flush
        actions={
          <button type="button" className="btn btn-small" onClick={() => open(EMPTY)}>
            <PlusIcon />
            Add user
          </button>
        }
      >
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Username</th>
                <th>Access</th>
                <th>Last sign-in</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {users?.map((user) => (
                <tr key={user.id}>
                  <td>
                    {nameOf(user)}
                    {user.id === me.id && <span className="muted"> (you)</span>}
                  </td>
                  <td className="muted">{user.username}</td>
                  <td>{access(user)}</td>
                  <td className="muted">
                    {user.last_login_at ? formatDateTime(user.last_login_at) : "Never"}
                  </td>
                  <td>
                    <div className="row-actions">
                      <button
                        type="button"
                        className="btn btn-small"
                        onClick={() =>
                          open({
                            id: user.id,
                            username: user.username,
                            display_name: user.display_name ?? "",
                            password: "",
                            is_admin: user.is_admin,
                            permissions: user.permissions,
                          })
                        }
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn btn-small"
                        disabled={user.id === me.id}
                        onClick={() => setDeleting(user)}
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {deleting && (
        <ConfirmDialog
          title="Delete user"
          message={`Delete ${nameOf(deleting)}? They are signed out right away. The library stays as it is.`}
          confirmLabel="Delete user"
          onConfirm={confirmDelete}
          onCancel={cancelDelete}
        />
      )}
    </>
  );
}
