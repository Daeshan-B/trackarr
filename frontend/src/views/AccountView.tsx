import { useState } from "react";
import type { User } from "../api";
import { PERMISSIONS, isAllowed, useUser } from "../auth";
import LoginForm from "../components/LoginForm";
import { Alert, PageHeader, Panel } from "../components/ui";

export default function AccountView({
  onChanged,
  onSignOut,
}: {
  onChanged: (user: User) => void;
  onSignOut: () => void;
}) {
  const user = useUser();
  const [saved, setSaved] = useState(false);
  const allowed = PERMISSIONS.filter((item) => isAllowed(user, item.key));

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
      {saved && <Alert kind="success">Your login was updated.</Alert>}
      <Panel title="Username and password">
        <LoginForm
          user={user}
          onSaved={(next) => {
            setSaved(true);
            onChanged(next);
          }}
        />
      </Panel>
      <Panel title="What you can do">
        {user.is_admin
          ? "Everything. You are an admin."
          : ["View the library", ...allowed.map((item) => item.label)].join(" · ")}
      </Panel>
    </>
  );
}
