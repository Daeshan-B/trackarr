/** Who is signed in and what they may do. The server checks this again. */

import { createContext, useContext } from "react";
import type { Permission, User } from "./api";

export const PERMISSIONS: Array<{ key: Permission; label: string; hint: string }> = [
  { key: "request", label: "Add and download", hint: "Add, search for and grab songs" },
  { key: "delete", label: "Delete", hint: "Delete tracks and albums with their files" },
  { key: "settings", label: "Change settings", hint: "Indexers, download clients and profiles" },
];

/** What to call someone. Accounts from before display names only have a username. */
export function nameOf(user: User): string {
  return user.display_name || user.username;
}

export function isAllowed(user: User, permission: Permission): boolean {
  return user.is_admin || user.permissions.includes(permission);
}

export const UserContext = createContext<User | null>(null);

export function useUser(): User {
  const user = useContext(UserContext);
  if (!user) throw new Error("No user is signed in");
  return user;
}

export function useCan(permission: Permission): boolean {
  return isAllowed(useUser(), permission);
}
