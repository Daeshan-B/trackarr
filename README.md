<p align="center">
  <img src="https://raw.githubusercontent.com/Daeshan-B/trackarr/main/frontend/public/logo.png" alt="Trackarr logo" width="140" />
</p>

<h1 align="center">Trackarr</h1>

<p align="center">Get the songs you want, without downloading the whole album.</p>

<p align="center">
  <a href="https://github.com/Daeshan-B/trackarr/releases"><img src="https://img.shields.io/github/v/release/Daeshan-B/trackarr?label=release&color=7c3aed" alt="Latest release"></a>
  <a href="https://github.com/Daeshan-B/trackarr/actions"><img src="https://img.shields.io/github/actions/workflow/status/Daeshan-B/trackarr/docker.yml?branch=main&label=build" alt="Build status"></a>
  <a href="https://github.com/Daeshan-B/trackarr/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Daeshan-B/trackarr?color=7c3aed" alt="License"></a>
  <a href="#install"><img src="https://img.shields.io/badge/linux-amd64%20%7C%20arm64-7c3aed" alt="Linux amd64 and arm64"></a>
  <a href="https://hub.docker.com/r/dabuseck/trackarr"><img src="https://img.shields.io/docker/pulls/dabuseck/trackarr?color=7c3aed" alt="Docker pulls"></a>
  <a href="https://hub.docker.com/r/dabuseck/trackarr"><img src="https://img.shields.io/docker/stars/dabuseck/trackarr?color=7c3aed" alt="Docker stars"></a>
</p>

Pick a song and Trackarr finds it, downloads it, tags it and files it neatly in your
music folder. If you like Sonarr, Radarr or Lidarr, you'll feel at home: Trackarr is
the same idea, built around single tracks.

![Your albums in Trackarr](https://raw.githubusercontent.com/Daeshan-B/trackarr/main/docs/screenshots/albums.jpg)

## What it does

- **Finds the right song.** Search by artist and title, with the original version listed first.
- **Downloads just that song**, even when the torrent holds the full album.
- **Remembers the album**, so you can go back and request more songs from it later.
- **Keeps your library tidy** with proper names, tags, cover art and folders.
- **Keeps looking** for songs that aren't available yet, and switches when a download gets stuck.
- **Imports your lists** from a CSV or JSON file.
- **Has user accounts**, so you choose who can download, delete or change settings.

## Screenshots

| Add a track | Get more from an album |
|---|---|
| ![Searching for a song](https://raw.githubusercontent.com/Daeshan-B/trackarr/main/docs/screenshots/add-track.jpg) | ![Requesting songs from an album](https://raw.githubusercontent.com/Daeshan-B/trackarr/main/docs/screenshots/album.jpg) |
| **Your tracks** | **Downloads and seeding** |
| ![Track list](https://raw.githubusercontent.com/Daeshan-B/trackarr/main/docs/screenshots/tracks.jpg) | ![Download progress and seeding](https://raw.githubusercontent.com/Daeshan-B/trackarr/main/docs/screenshots/downloads.jpg) |
| **Users and permissions** | **Sign in** |
| ![Adding a user](https://raw.githubusercontent.com/Daeshan-B/trackarr/main/docs/screenshots/users.jpg) | ![Sign-in page](https://raw.githubusercontent.com/Daeshan-B/trackarr/main/docs/screenshots/login.jpg) |

## What you need

- [Docker](https://docs.docker.com/get-docker/)
- [Prowlarr](https://prowlarr.com/), which connects Trackarr to your indexers
- [qBittorrent](https://www.qbittorrent.org/) or [SABnzbd](https://sabnzbd.org/)

Picking a single song out of an album works with qBittorrent.

Trackarr runs on **Linux** in Docker — the published image is built for both `amd64` and
`arm64` (Raspberry Pi included). It works the same way on macOS and Windows.

## Install

The image is on Docker Hub (`dabuseck/trackarr`) and GitHub (`ghcr.io/daeshan-b/trackarr`).

```bash
mkdir trackarr && cd trackarr
curl -O https://raw.githubusercontent.com/Daeshan-B/trackarr/main/docker-compose.yml
docker compose up -d
```

Or run it straight from Docker Hub:

```bash
docker run -d --name trackarr -p 8686:8686 \
  -e PUID=1000 -e PGID=1000 -e TZ=UTC \
  -v ./config:/config -v ./downloads:/downloads -v ./music:/music \
  dabuseck/trackarr:latest
```

Then open **http://localhost:8686**.

Sign in with:

- **Username:** `admin`
- **Password:** `trackarr`

You're asked for your name and your own username and password right away.

Trackarr creates three folders:

| Folder | What's in it |
|--------|--------------|
| `music` | Your finished songs |
| `downloads` | Where your download client should save files |
| `config` | Your settings and library. Back this one up. |

> [!WARNING]
> Sign in and change the default login as soon as you install Trackarr. It's made for your
> home network. To reach it from outside, use a VPN or put it behind HTTPS.

## Set up

1. **Connect Prowlarr.** Go to **Settings → Indexers** and enter your Prowlarr address and
   API key. Your indexers appear on their own.
2. **Add your download client.** Go to **Settings → Download Clients**, fill in the
   details and test the connection.
3. **Choose your root folder.** Go to **Settings → Media Management** and set where your
   music lives (defaults to `/music`). You can also change the naming format and see a live
   preview of how songs will be filed.
4. **Choose your quality.** Go to **Settings → Profiles** and pick the formats you want.
   Turn on **Auto grab** if you want scheduled searches to download songs for you.

**Two tips that save a lot of trouble**

- Use your computer's network address, like `192.168.1.10`, instead of `localhost` when
  connecting Prowlarr or your download client.
- If your download client doesn't run in Docker, set **Download folder on the client** to
  the full path of Trackarr's `downloads` folder, like `/Users/you/trackarr/downloads`.

## Use it

- **Get a song:** open **Add Track**, search for it, and add the version you want.
- **Pick a download yourself:** open **Tracks**, then click **Search** next to the song.
- **Get more from an album:** open **Albums**, click the album and request more songs.
  They're listed once you've downloaded something from that album's torrent.
- **Check progress:** open **Downloads**. Group by artist or album, cancel a download, or
  click **Try another** if one is stuck.
- **Change your name or password:** click your name at the bottom of the menu.
- **Clean up:** **Settings → Maintenance** fixes album details and removes songs that never
  downloaded.

> [!IMPORTANT]
> **Never delete your torrents from qBittorrent.** Trackarr uses them to get you more songs from
> the same album. If you don't want one seeding, just stop it. But don't be a dick: seed!

## Add other people

Go to **Settings → Users** and click **Add user**. Give them a temporary password; they
choose their own login the first time they sign in. Everyone shares the same library.

| Permission | Lets them |
|------------|-----------|
| *(none)* | View the library and downloads |
| Add and download | Add, search for and download songs |
| Delete | Delete tracks and albums, including the files |
| Change settings | Change indexers, download clients and other settings |
| Admin | Do everything, including managing users |

## If something isn't working

| Problem | Try this |
|---------|----------|
| A download shows an error | Check **Download folder on the client** (see the tips above). |
| A download is stuck | Click **Try another**. Trackarr also does this by itself after 6 hours. |
| Finished downloads don't appear | Make sure your client saves into Trackarr's `downloads` folder. |
| No results for a song | Check **Settings → Indexers** for indexers with errors. |
| You forgot your password | Ask an admin to reset it. If you're the only admin, run `docker exec trackarr python -m app.reset_admin`. |
| Song search is slow or fails | MusicBrainz, the free music database, is busy. Wait a moment and try again. |

Still stuck? [Open an issue](https://github.com/Daeshan-B/trackarr/issues). Want to help? See
[CONTRIBUTING](CONTRIBUTING.md).

## Update

```bash
docker compose pull
docker compose up -d
```

Your settings and music are kept.

## Please note

You are responsible for what you download and for following the laws where you live.

---

Created by Daeshan · [MIT License](LICENSE)
