# Rust Jukebox

Play MIDI songs on the instruments in the game [Rust](https://rust.facepunch.com/), alone or as a band with friends.
Pick a song, click **Copy**, paste the command in the game.

![Main window](docs/main.png)

It uses the game's own [.mid support](https://wiki.facepunch.com/rust/Instruments): the app puts a song in Rust's
`instruments` folder and gives you the `instruments.playrecording` command. It does not change game files, read
the game's memory or press keys for you.

## Features

- **Made for your instrument.** Rust plays every track of a MIDI file on one instrument. The app removes drum tracks,
  moves notes into the instrument's range and limits how many sound at once.
- **Band mode.** Splits a song into melody, harmony, chords, bass and drums for up to 8 players.
- **Setlist.** Star songs, order them and give each its own key.
- **Sharing.** Makes one zip with the app, your chosen songs and band parts for friends.
- **Preview.** Double-click to listen, click to pause.
- **Your own songs.** Add MIDI files, or sort them into folders by genre and instrument.

![Band window](docs/band.png)

## Start

**[Download Rust Jukebox for Windows](https://github.com/JustJimer/rust-jukebox/releases/latest/download/Rust.Jukebox.exe)**
(10 MB, no Python needed)

1. Put `Rust.Jukebox.exe` in its own folder. It keeps your songs and settings next to itself.
2. Start it. Windows may warn about an unknown app, because it is not signed. To run it anyway, choose **More info**,
   then **Run anyway**.

All versions are on the [releases page](https://github.com/JustJimer/rust-jukebox/releases).

### Run from source

With [Python 3.9 or newer](https://www.python.org/downloads/) you can use the code directly. Nothing else has to be
installed. Download this repository, unpack it and double-click `Rust Jukebox.pyw`. To build the `.exe` yourself, run
`python tools/build_exe.py`.

## Play

1. Choose your instrument under **I play**.
2. Click **Copy** on a song. The app finds Rust through Steam and puts the song in its `instruments` folder.
3. In Rust, hold the instrument, press F1, paste, Enter.

**Bind to K** copies a command that ties the song to a key. **Right-click tune** replaces the instrument's built-in
tune; undo it in Rust with `instruments.clearautoplayoverride`.

For a band, every player clicks **Copy bind** on their own line in their own app, pastes it once in Rust, and
everybody presses their key at the same moment.

## Your songs

On first start the app copies a few [free examples](examples/README.md) into `library`. Add more with
**Add MIDI files…**, or put them in folders:

```
library/
  My songs/Song.mid
  Rock/Song.mid                         genre
  Rock/Acoustic Guitar/Song.mid         genre / instrument it was made for
  looks.json                            optional icons and colours
```

`looks.json` can style your own folders. `"big": true` lists a folder separately and keeps it out of "All songs":

```json
{"Classical archive": {"icon": "🎼", "color": "#d9b98a", "big": true}}
```

Many MIDI files online are arrangements of copyrighted music. Only add and share files you have the right to use.
Your songs and settings are in `.gitignore`, so they are not committed.

## Limits

- Windows only.
- The Cowbell and Canbourine are not supported.
- The preview uses Windows' built-in sounds, so it only approximates Rust.
- Players in a band start by hand, so long songs can drift apart.

## Development

```
python tests/test_app.py         tests; they never touch the real game folder
python tools/make_examples.py    writes the example songs again
python tools/build_exe.py        builds Rust Jukebox.exe
```

| File | What it does |
| --- | --- |
| `rust_jukebox/midi.py` | Reads, arranges and writes MIDI |
| `rust_jukebox/band.py` | Splits a song into parts |
| `rust_jukebox/library.py` | Songs, names, setlist, Rust folder, sharing |
| `rust_jukebox/app.py`, `widgets.py`, `band_window.py` | Interface |
| `rust_jukebox/player.py` | Preview |

## Licence

Code: [MIT](LICENSE). Example songs: [CC0](examples/README.md). Instrument ranges are from
[rust.wiki](https://rust.wiki/instruments).

A fan project, not affiliated with or endorsed by Facepunch Studios. Not related to the Rust programming language.
