# Help Us Help You: what Homebrew shares, if you say yes

Homebrew asks once if you would share some information about your hardware. It helps to understand which units and cars
Homebrew and its apps run on, and to make them better.

* **Nothing is sent unless you say yes.** If you say no, you are never asked again. If you close Homebrew without an answer,
  that is a no too.
* If you say yes, it is sent once. A new version of Homebrew does not send it again. Only a change of the list below does.
* **Settings, "Share car metrics"** switches it on or off at any time. "What is shared" shows your whole report, word for word.
* If you want to share it again, with a later version, the info page has a button for that.
* It is only tried right after Homebrew has reached the internet, and never while it works in the background. If it fails,
  this version of Homebrew does not try again. The next one does, once.
* There is no number for the car or the unit in it, so two reports cannot be told to come from the same car.

## The full list

This is everything, format 1. What cannot be read is sent as `"unknown"`. The examples are made up.

| Field | Example | What it is |
|---|---|---|
| `format` | `1` | which version of this list it is |
| **`homebrew`** | | |
| `version` | `"1.5.0"` | the version of Homebrew |
| `channel` | `"release"` | `release` or `beta` |
| **`unit`** | | |
| `ihu` | `"3.0"` | the version of the head unit: 3.0, 3.1 or 3.2 |
| `ihu_from` | `"detected"` | whether Homebrew found that out (`detected`) or it was set by hand (`chosen`) |
| `board_revision` | `3` | the revision of its circuit board |
| `board_structure` | `"0x00020000"` | the variant of that board |
| `windows_ce` | `"7.0.2800"` | the version of its Windows CE |
| **`hardware`** | | |
| `cpu` | `"ARM level 7 revision 1"` | the kind of processor |
| `cores` | `2` | how many cores it has |
| `cpu_features` | `"0x00000016"` | what the processor can do, one bit for each feature that Windows CE knows |
| `gpu` | `"SGX"` | the graphics: `SGX` or `RGX` |
| `ram_mb`, `ram_free_mb` | `1024`, `400` | the memory, and how much of it was free, in MB |
| `storage_gb`, `storage_free_gb` | `8`, `5` | the storage that apps are on, and how much of it was free, in GB |
| **`car`** | | numbers that the unit itself uses, not names |
| `model_code` | `9` | the model |
| `year` | `2017` | the model year, see below |
| `engine_code` | `9` | the engine |
| `propulsion_code` | `9` | the kind of drive |
| `gearbox_code` | `9` | the gearbox |
| `ihu_level_code` | `9` | the equipment level of the head unit |
| `amplifier_code` | `9` | the amplifier and the speakers |
| `steering_code` | `9` | the side the steering wheel is on |
| `driver_display_code` | `9` | the kind of display behind the steering wheel |
| `head_up_display_code` | `9` | whether there is a head-up display |
| `connectivity_code` | `9` | the module for the mobile network |

**The model year is worked out in the car from the VIN.** It is one of its 17 characters. The program reads the VIN from
the unit for that, takes that character and wipes its copy at once. The VIN is not sent, saved or written to a log.

## What is never in it

The VIN, serial numbers, a number for the installation, names of phones or networks, position, country, mileage, speed,
installed apps, repositories, settings, what you do, logs.

A server always sees the internet address that something is sent from. This one uses it for a moment, to slow down whoever
sends too much, and does not store it. It stores the day, not the time. Reports are deleted after 12 months.

## How it is built

* `core/platform/hardware.c` reads, and only reads. The car's settings come from the unit's `AppSettingLib.dll`. They are
  read in a thread of their own, with a time limit. If that ever ends the program, this version does not try it again.
* `core/store/telemetry.c` writes the report, asks for nothing without a yes and sends it. What the server answers is not
  used, apart from its status.
* `server/` is the server: a Cloudflare Worker that can take a report and nothing else. It has no way to read any. It keeps
  only the fields it knows, with values that make sense. `node server/test.mjs` tests it.
* `server/front/` is what has the public address, a Cloudflare Pages project: it hands a report on to the Worker, which has no
  address of its own. So the address holds a name that was chosen for it, and nothing about the account behind it.
* The address of the server is in every copy of the program, so it is no secret and nothing depends on it being one. It is
  not in the source, so that other people's builds send nothing: `build.py` takes it from the environment variable
  `TELEMETRY_URL`, which the automatic build has from the repository's secrets. Without it there is no telemetry and no
  question. With `preview` the question and the report are shown and nothing is sent; betas are built like that as long as
  there is no address.
* Anybody can send made-up reports to such a server, so the numbers are a hint and no proof. It takes 2000 a day at most.

### Putting the server online

With wrangler, logged in to the account. The real settings stay in `server/local/`, which git ignores.

1. `wrangler d1 create telemetry`. Copy `server/wrangler.toml` to `server/local/wrangler.toml`, put the database's ID in and
   make it `main = "../src/worker.js"`.
2. In `server/`: `wrangler d1 execute telemetry --remote -c local/wrangler.toml --file schema.sql`, then
   `wrangler deploy -c local/wrangler.toml`.
3. Copy `server/front.toml.example` to `server/local/front/wrangler.toml` and put a name in. In that folder:
   `wrangler pages project create <name> --production-branch main`, then `wrangler pages deploy --branch main`. A new address
   answers with 522 for the first minutes.
4. The repository's secret `TELEMETRY_URL` is `https://<name>.pages.dev/v1/report`.

`CLOSED = "1"` in the settings and step 2 again tells every car to stop sending with the version it has.
