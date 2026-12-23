import { useState, type FormEvent } from "react";
import { api, type User } from "../api";
import { PERMISSIONS, isAllowed, useUser } from "../auth";
import DisplayNameField from "../components/DisplayNameField";
import LoginForm from "../components/LoginForm";
import { Alert, PageHeader, Panel } from "../components/ui";
import { errorMessage } from "../messages";

export default function AccountView({
  onChanged,
  onSignOut,
}: {
  onChanged: (user: User) => void;
  onSignOut: () => void;
}) {
  const user = useUser();
  const [notice, setNotice] = useState<string | null>(null);
  const allowed = PERMISSIONS.filter((item) => isAllowed(user, item.key));

  function saved(next: User, message: string) {
    setNotice(message);
    onChanged(next);
  }

  return (
    <>
      <PageHeader
        title="My account"
        actions={
          <button type="button" className="btn" onClick={onSignOut}>
            Sign out
          </button>
        }
      />
      {notice && <Alert kind="success">{notice}</Alert>}
      <Panel title="Display name">
        <DisplayNameForm user={user} onSaved={(next) => saved(next, "Your name was updated.")} />
      </Panel>
      <Panel title="Username and password">
        <LoginForm user={user} onSaved={(next) => saved(next, "Your login was updated.")} />
      </Panel>
      <Panel title="What you can do">
        {user.is_admin
          ? "Everything. You are an admin."
          : ["View the library", ...allowed.map((item) => item.label)].join(" · ")}
      </Panel>
    </>
  );
}

function DisplayNameForm({ user, onSaved }: { user: User; onSaved: (user: User) => void }) {
  const [name, setName] = useState(user.display_name ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      onSaved(await api.changeDisplayName(name));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="login-form" onSubmit={submit}>
      {error && <Alert kind="error">{error}</Alert>}
      <DisplayNameField value={name} onChange={setName} />
      <button className="btn btn-primary" type="submit" disabled={saving}>
        {saving ? "Saving…" : "Save name"}
      </button>
    </form>
  );
}
