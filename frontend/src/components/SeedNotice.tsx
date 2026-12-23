import { AlertIcon } from "./Icons";
import { Alert } from "./ui";

/** Why torrents must stay in the client, shown wherever deleting one is tempting. */
export default function SeedNotice() {
  return (
    <Alert kind="warning">
      <AlertIcon />
      <span>
        <strong>Never delete your torrents from qBittorrent.</strong> Trackarr uses them to get you
        more songs from the same album. If you don’t want one seeding, just stop it. But don’t be a
        dick: seed!
      </span>
    </Alert>
  );
}
