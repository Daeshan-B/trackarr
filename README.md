<p align="center">
  <img src="frontend/public/logo.png" alt="Trackarr logo" width="140" />
</p>

<h1 align="center">Trackarr</h1>

<p align="center">Get the songs you want, without downloading the whole album.</p>

Pick a song and Trackarr finds it, downloads it, tags it and files it neatly in your
music folder. If you like Sonarr, Radarr or Lidarr, you'll feel at home: Trackarr is
the same idea, built around single tracks.

## What it does

- **Finds the right song.** Search by artist and title, with the original version listed first.
- **Downloads just that song**, even when the torrent holds the full album.
- **Remembers the album**, so you can go back and request more songs from it later.
- **Keeps your library tidy** with proper names, tags, cover art and folders.
- **Keeps looking** for songs that aren't available yet.
- **Imports your lists** from a CSV or JSON file.

## What you need

- [Docker](https://docs.docker.com/get-docker/)
- [Prowlarr](https://prowlarr.com/), which connects Trackarr to your indexers
- [qBittorrent](https://www.qbittorrent.org/) or [SABnzbd](https://sabnzbd.org/)

Picking a single song out of an album works with qBittorrent.

## Install

```bash
git clone https://github.com/Daeshan-B/trackarr.git
cd trackarr
docker compose up -d
```

Then open **http://localhost:8686**. The first start takes a few minutes.

Trackarr creates three folders:

| Folder | What's in it |
|--------|--------------|
| `music` | Your finished songs |
| `downloads` | Where your download client should save files |
| `config` | Your settings and library. Back this one up. |

> [!WARNING]
> Trackarr has no login. Keep it on your home network and don't expose it to the internet.

## Set up

1. **Connect Prowlarr.** Go to **Settings → Indexers** and enter your Prowlarr address and
   API key. Your indexers appear on their own.
2. **Add your download client.** Go to **Settings → Download Clients**, fill in the
   details and test the connection.
3. **Choose your quality.** Go to **Settings → Profiles** and pick the formats you want.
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
- **Check progress:** open **Downloads**.
- **Clean up:** **Settings → Maintenance** fixes album details and removes songs that never
  downloaded.

## If something isn't working

| Problem | Try this |
|---------|----------|
| A download shows an error | Check **Download folder on the client** (see the tips above). |
| Finished downloads don't appear | Make sure your client saves into Trackarr's `downloads` folder. |
| No results for a song | Check **Settings → Indexers** for indexers with errors. |
| Song search is slow or fails | MusicBrainz, the free music database, is busy. Wait a moment and try again. |

Still stuck? [Open an issue](https://github.com/Daeshan-B/trackarr/issues).

## Update

```bash
git pull
docker compose up -d --build
```

Your settings and music are kept.

## Please note

You are responsible for what you download and for following the laws where you live.

---

Created by Daeshan · [MIT License](LICENSE)
