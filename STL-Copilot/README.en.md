<p align="right"><a href="README.md">Deutsch</a> · <b>English</b></p>

<p align="center"><img src="app/static/logo.svg" width="96" alt="STL-Lotse logo"></p>

# STL-Lotse

**Your 3D printing collection in the browser.** STL-Lotse shows the folders on your NAS, server or Windows PC as projects: with rotatable 3D previews, descriptions, search, downloads and direct opening in your slicer.

Version 1.12.1 · Developed by [ossilampe](https://github.com/ossilampe) · For NAS and servers (Docker) or as a [Windows program](https://github.com/ossilampe/Windows/tree/main/STL-Copilot) (page in German)

> **New name:** up to version 1.11.0, STL-Lotse was called STL-Copilot. “Lotse” is German for a harbour pilot. Your data stays, and you update as before. The image, container and addresses are still called `stl-copilot` behind the scenes, so that existing installations keep getting updates.

![Projects with 3D previews](bilder/projekte-dunkel.png)

All models in the overview rotate when you move the mouse over them or drag them:

![Rotating 3D previews](bilder/drehen.gif)

*The pictures show sample data and the German interface. The interface is also available in English and six other languages: **Settings → Appearance → Language**.*

## Contents

- [What it can do](#what-it-can-do)
- [Tour with pictures](#tour-with-pictures)
- [Installation with Docker](#installation-with-docker)
- [Installation on Windows](#installation-on-windows)
- [Forgotten password](#forgotten-password)
- [Comparison with MakerWorld](#comparison-with-makerworld)
- [Updating and backing up](#updating-and-backing-up)
- [Container settings](#container-settings)
- [Android app and API](#android-app-and-api)
- [Troubleshooting](#troubleshooting)
- [For developers](#for-developers)
- [License](#license)
- [Changes](CHANGELOG.md) (in German)

## What it can do

**Collection and folders**

- Your folder structure is the project structure, nothing is imported, moved or renamed
- As many libraries as you like, read-only if you prefer
- View as tiles, list with details or simple list
- Search in names and descriptions, sorting and favourites
- [Tags and “Printed”](#tags-printed-and-duplicate-files) with filters, also for many files at once
- Find duplicate files, even if their names differ
- [Filter by material and print time](#print-time-weight-and-filament)
- Lists remember your position when you go back

**Preview and print details**

- Rotatable 3D models for STL, 3MF, OBJ, STEP and GLB
- G-code as print paths, layer by layer
- Print time, weight, filaments with colour and settings from 3MF and G-code
- Dimensions and volume of the model
- Part images from Fusion, SolidCraft and FreeCAD files, dedicated icons for other CAD programs

**Description and origin**

- Show md files from the folder and edit them right in the browser
- Show author, license and source, or enter them yourself
- [Comparison with MakerWorld](#comparison-with-makerworld): see which projects are already published and take over the description, also for downloaded models

**Printing and downloading**

- On a computer, open files with one click in Bambu Studio, OrcaSlicer, Anycubic Slicer Next or Creality Print, you choose which ones in the settings
- If you like, [any other program](#opening-with-other-programs), for example FreeCAD
- Download single files or whole folders as ZIP

**Users and operation**

- Readers, editors and administrators with their own permissions
- API tokens for apps and scripts, with QR code, individually revocable
- Setup in the browser, one-click updates if you want them
- Light or dark, your own colours, 8 languages (German, English, Spanish, French, Italian, Dutch, Swedish, Turkish), also on the phone

What was added in which version is listed in the [changelog](CHANGELOG.md) and under [Releases](https://github.com/ossilampe/Docker/releases) (both in German).

### Which files have a preview

| Type | Formats |
|---|---|
| 3D models | STL, 3MF, OBJ, STEP/STP, GLB |
| Print paths | G-code, `.gcode.3mf` |
| Images | JPG, PNG, WebP, GIF, SVG, BMP, AVIF |
| Documents and text | PDF, MD, TXT, CSV, JSON, YAML, XML, SCAD, source code |
| Video and audio | MP4, WebM, MP3, OGG, WAV |
| Archives | ZIP (list of contents) |

CAD files from Fusion, SolidCraft, FreeCAD, Blender, SketchUp, SolidWorks, Inventor and other programs get their own coloured icon and can be downloaded. For Fusion, SolidCraft and FreeCAD, the tile shows the part if the file contains a preview image. The detail view of each file shows author, license and source, as far as they are given in the file or in a `LICENSE.txt` next to it, for example for models from MakerWorld and Thingiverse. If they are missing, you can enter them for a whole folder or a single file. The print files themselves stay unchanged. The icons are self-drawn, all program names belong to their respective owners.

![CAD files with part image and icon](bilder/cad-vorschau.png)

## Tour with pictures

### Project folder

Clicking a project opens the folder with its description and all files. Subfolders such as “STL” or “Images” belong to the project.

![Opened project folder](bilder/ordner.png)

### Editing the description

You write on the left and see the result on the right. Images from the folder are inserted from a selection. Before each save, the previous version is backed up.

![Editing the description](bilder/beschreibung-bearbeiten.png)

STL-Lotse looks for `Beschreibung.md`, `README.md`, `description.md` and `index.md`, then for the first other md file.

### Viewing a model and opening it in the slicer

The large view shows dimensions, volume and build plate. Use the arrow keys to move on.

![3D view of an STL model](bilder/viewer-stl.png)

| 3MF | G-code layer by layer |
|:---:|:---:|
| ![3MF file](bilder/viewer-3mf.png) | ![G-code with layer slider](bilder/viewer-gcode.png) |

> [!NOTE]
> The slicer buttons only exist on a computer, because the slicers do not run on phones. Tick the ones you want to see under **Settings → Slicer**. For OrcaSlicer, the association for `orcaslicer://` links must be enabled in the OrcaSlicer preferences.

**Anycubic Slicer Next** (version 2 or later) does not register its link with Windows itself. Therefore open the Command Prompt once on every Windows PC and run this command:

```bat
reg copy HKCR\acnext HKCU\Software\Classes\anycubicslicer /s /f
```

It only copies the slicer's existing entry for your Windows account. The [Windows program](https://github.com/ossilampe/Windows/tree/main/STL-Copilot) does not need this. On Mac and Linux, download the file and open it in the slicer.

**Creality Print** is also ticked under **Settings → Slicer**. It is best to open STL-Lotse via the http address with the IP of the server for this, because the import in Creality Print can fail with https addresses.

### Opening with other programs

Right-clicking the large model shows all ways to open the file. Dragging with the right button still moves the model. For programs other than the slicers, tick the box under **Settings → Slicer → Other programs**, it is off by default.

- **Windows program: “Open with …”.** Windows asks for the program. It receives a copy from the folder `Downloads\STL-Lotse`, the file in your collection stays unchanged. For assemblies, the copy lacks the linked parts.
- **Docker in the browser: “Open locally”.** A web page is not allowed to open the Windows menu. STL-Lotse therefore only calls a neutral link, and you set up yourself on your computer what it starts:

```
stlcopilot://open?path=/Library/Folder/File.FCStd
```

The link contains the name of the library and the path of the file inside it, special characters are encoded (`%20` for a space). Your script adds the location of the folder on your computer.

> Other websites can call such a link too. Your script must therefore only open files from your print folder and must reject paths containing `..`. There is no support here for the setup on your computer.

### Print time, weight and filament

STL-Lotse reads the print details from 3MF and G-code files. The most important ones are already on the tile:

![Tiles with print time, weight and filament colours](bilder/druck-kacheln.png)

Clicking it adds all the details: amount per filament, plates with image and parts, layer height, infill, walls, nozzle and printer.

| Sliced file | Project file |
|:---:|:---:|
| ![Print details of a sliced file](bilder/druck-geslict.png) | ![Print details of a project file](bilder/druck-projekt.png) |

| File | Filament, colours, settings | Print time and amounts |
|---|:---:|:---:|
| Sliced file `.gcode.3mf` | yes | yes |
| G-code from Bambu Studio, OrcaSlicer, PrusaSlicer | yes | yes |
| G-code from Cura | partly | time and length |
| Project file `.3mf` from Bambu Studio or OrcaSlicer | yes | no |

In the lists and in every folder you can filter by **Material** and **Print time**, for example PETG up to 2 hours. In a folder, files in its subfolders count too. A project is shown if one file in it matches. The filter appears as soon as print details have been read.

> [!NOTE]
> Project files contain no print time and no weight, because these only exist after slicing. Export the plate from Bambu Studio as a sliced file if you want to see them.

### Three views

| Tiles | List with details | List |
|:---:|:---:|:---:|
| ![Tiles](bilder/ansicht-kacheln.png) | ![List with details](bilder/ansicht-details.png) | ![List](bilder/ansicht-liste.png) |

### Tags, Printed and duplicate files

In every folder and in the large view you can add tags and mark prints with a date and a note. With **Select** you can do this for many at once. You can then filter the projects by **Printed** or **Not printed yet**, or click a tag on the left.

![Projects with tags and print mark](bilder/schlagwoerter.png)

**Duplicate files** compares the content of print files, CAD files and archives, not the name. STL-Lotse only shows the copies, nothing is deleted.

![Duplicate files](bilder/doppelte-dateien.png)

Tags and marks are stored only in the STL-Lotse database. They belong to the path of the file: if you rename or move it, they are lost.

### Light or dark, as you like

![Light design](bilder/projekte-hell.png)

![Appearance settings](bilder/einstellungen-darstellung.png)

### On the phone

| Projects | Folder | Model |
|:---:|:---:|:---:|
| ![Projects on the phone](bilder/handy-projekte.png) | ![Folder on the phone](bilder/handy-ordner.png) | ![Model on the phone](bilder/handy-viewer.png) |

### Managing users

| Role | View and download | Edit descriptions | Manage users and libraries |
|---|:---:|:---:|:---:|
| Reader | yes | no | no |
| Editor | yes | yes | no |
| Administrator | yes | yes | yes |

![User management](bilder/einstellungen-benutzer.png)

### Libraries and system

| Libraries | System |
|:---:|:---:|
| ![Libraries](bilder/einstellungen-bibliotheken.png) | ![System settings](bilder/einstellungen-system.png) |

## Installation with Docker

### What you need

- a server or NAS with **Docker** and **Docker Compose**
- the folder that holds your print files, for example `/volume1/Name/3D`

STL-Lotse has been tested on a UGREEN NAS with an Intel/AMD processor (x86-64).

### 1. Find out your user number

The container should run as the user who owns your files:

```bash
id
```

The output contains, for example, `uid=1000` and `gid=10`. In the next step this becomes `user: "1000:10"`.

### 2. Create docker-compose.yml

This one file is all you need. Adjust `user` and the print folder in front of `:/bibliotheken/3D-Prints`:

```yaml
services:
  stl-copilot:
    image: ghcr.io/ossilampe/stl-copilot:latest
    container_name: stl-copilot
    restart: unless-stopped
    user: "1000:1000"              # user and group number from step 1
    ports:
      - "8095:8080"                # left: the port under which you open the page
    environment:
      TZ: Europe/Berlin            # your time zone
    cap_drop:
      - ALL                        # the container needs no special privileges
    security_opt:
      - no-new-privileges:true
    volumes:
      - daten:/data                # database and previews
      - /volume1/Name/3D:/bibliotheken/3D-Prints   # left: your print folder

volumes:
  daten:
    name: stl-copilot-daten
```

> [!NOTE]
> Some names are German: `/bibliotheken/` (“libraries”) is the fixed place inside the container where STL-Lotse looks for your folders, so keep it exactly as it is. Only the name after it, here `3D-Prints`, is up to you. `daten` (“data”) is the name of the Docker volume, and the commands further down use it too.

Depending on your device, the line can look like this (your number or name may differ):

| Device | Line under `volumes` |
|---|---|
| UGREEN | `- /volume1/Name/3D:/bibliotheken/3D-Prints` |
| Synology | `- /volume1/3D-Prints:/bibliotheken/3D-Prints` |
| QNAP | `- /share/CACHEDEV1_DATA/3D-Prints:/bibliotheken/3D-Prints` |
| Unraid | `- /mnt/user/3D-Prints:/bibliotheken/3D-Prints` |
| TrueNAS | `- /mnt/POOL/3D-Prints:/bibliotheken/3D-Prints` |
| Linux server | `- /srv/3D-Prints:/bibliotheken/3D-Prints` |

For each further folder, add a line with its own name, for example `- /volume1/Name/CAD:/bibliotheken/CAD`.

> [!IMPORTANT]
> Share only your print folders, not the whole drive. STL-Lotse then cannot reach the rest of your data, not even in case of a security hole.

### 3. Start

```bash
docker compose up -d
```

Docker downloads the ready-made image of the latest version by itself. On a NAS you can also paste the text into the Docker interface as a new project.

### 4. Create the first account

Open `http://<server-address>:8095` and create your account.

> [!IMPORTANT]
> Do this right after starting: whoever opens the page first becomes administrator.

### 5. Check the print folders

STL-Lotse reads in the folders from step 2 by itself at the first start. You will find them under **Settings → Libraries**. If you share another folder later, click it there and choose **Use this folder**.

![Welcome window with examples for different NAS devices](bilder/willkommen.png)

The window appears on every reload until you tick **Don’t show again**.

### What happens to your files

STL-Lotse does not move, delete or rename anything. Only one single thing is ever written: the description (md file), when you save it in the browser or take it over from MakerWorld. With `:ro` after the folder, even that is ruled out.

### Access from outside

STL-Lotse is meant for the home network. When you are away, a VPN is the best choice. Behind a reverse proxy with https, enter its address as `TRUSTED_PROXY`.

## Installation on Windows

STL-Lotse is also available as a normal Windows program with a setup, without Docker and without signing in. Download and instructions (in German): **[STL-Lotse for Windows](https://github.com/ossilampe/Windows/tree/main/STL-Copilot)**

## Forgotten password

![Sign-in with help for a forgotten password](bilder/anmeldung.png)

**A user has forgotten their password:** An administrator sets a new one under **Settings → Users**. At the next sign-in, the user has to choose their own.

**No administrator can get in any more:** Then the console on the server helps. The command is called `verwaltung` (“administration”), it is built into the container and exists only under this German name.

```bash
docker exec -it stl-copilot verwaltung passwort NAME
```

The command deletes the old password and the API tokens, signs out all browsers of this user and shows a one-time password. Its output is in German:

```text
Das Passwort von „Anna“ ist gelöscht, alle Browser und Apps sind abgemeldet.

    Einmal-Passwort: xxxx-xxxx-xxxx

Beim nächsten Anmelden muss ein neues Passwort vergeben werden.
```

In English: Anna's password has been deleted, all browsers and apps are signed out. `Einmal-Passwort` is the one-time password. A new password has to be chosen at the next sign-in.

| Command | What it does |
|---|---|
| `verwaltung benutzer` | shows all users with their role |
| `verwaltung passwort NAME` | deletes password and API tokens and prints a one-time password |
| `verwaltung verwalter NAME` | unblocks a user and makes them administrator |

Put `docker exec -it stl-copilot` in front of every command. Names with spaces go in quotation marks.

## Comparison with MakerWorld

Under **Settings → MakerWorld** you can enter your own Bambu account, as a profile name, account number or link to one of your own models. No password is needed, only public information is read. STL-Lotse then shows for each project whether it is already published, and filters the projects accordingly. Projects are matched by file names and exact file sizes, or by hand if you prefer.

If a project has no description, STL-Lotse can put the one from MakerWorld into the folder as an md file, at the push of a button or automatically. Existing descriptions are never overwritten. The comparison runs once a day and only as long as an account is entered.

**Downloaded models:** If a folder has no description yet, the button **Get from MakerWorld** fetches the text of the model including author, license and link. You do not need an account for this. STL-Lotse reads from the files which model it is. If they do not say, paste the link.

![Project with the badge “On MakerWorld” and the description taken over](bilder/makerworld-projekt.png)

| Entering the account | Author and license |
|:---:|:---:|
| ![MakerWorld settings](bilder/einstellungen-makerworld.png) | ![Author and license in the detail view](bilder/urheber.png) |

## Updating and backing up

**Updating by hand:** Run this on the server in the folder of the compose file, not in the container's console. Settings and users are kept.

```bash
docker compose pull
docker compose up -d
```

Under **Menu → Update**, administrators can see whether there is a newer version. For this, STL-Lotse asks GitHub once a day. You can switch this off with `UPDATE_CHECK: "0"` under `environment`. If you want to stay on a fixed version, write for example `1.8.0` instead of `latest`.

**One-click updates (optional):** A container cannot replace itself, it needs a helper from the same image. Add it to the compose file under `services`:

```yaml
  update:
    image: ghcr.io/ossilampe/stl-copilot:latest
    container_name: stl-copilot-update
    restart: unless-stopped
    command: python -m app.update
    user: "0:0"
    network_mode: none
    security_opt:
      - no-new-privileges:true
    volumes:
      - daten:/data                # the same line as for stl-copilot
      - /var/run/docker.sock:/var/run/docker.sock
```

![Update page](bilder/update.png)

> [!WARNING]
> The helper runs as root and can control Docker. This amounts to full access to the server. It therefore has no network access and only knows the commands “status” and “start update”. The replacement itself is done by [Watchtower](https://github.com/nicholas-fedor/watchtower), which is started briefly just for this and only touches the STL-Lotse containers. If that is too much for you, leave the helper out and update by hand.

### Securing an older installation

Up to version 1.7.5, the template shared the whole drive and included the update helper. An update does not change existing compose files, you do that once yourself:

1. Look under **Settings → Libraries** to see which path your library has, for example `/nas/Name/3D`.
2. In the compose file, replace `- /volume1:/nas` with exactly this folder: `- /volume1/Name/3D:/nas/Name/3D`. The right side must be the same path as in step 1, then previews and favourites are kept. If the path starts with `/bibliotheken/`, the folder is already shared individually and you simply delete the line with `:/nas`.
3. If you do not need the update button, remove the `update` block.
4. Run `docker compose up -d --remove-orphans`.
5. Under **Settings → Apps & API**, delete old tokens marked “Forever” that you no longer need.

**Backing up:** Stop the container, pack the data into a file, start it again.

```bash
docker compose stop
docker run --rm -v stl-copilot-daten:/data:ro -v "$PWD":/backup alpine tar czf /backup/stl-copilot-data.tar.gz -C /data .
docker compose start
```

The data contains the database, the previews and the previous versions of your descriptions.

## Container settings

These settings are optional and go under `environment` in the `docker-compose.yml`:

| Name | Meaning |
|---|---|
| `TZ` | time zone, for example `Europe/Berlin` |
| `ADMIN_USER`, `ADMIN_PASSWORD` | creates the first administrator at startup instead of via the web page |
| `TRUSTED_PROXY` | address of the reverse proxy |
| `PREVIEW_JOBS` | simultaneous conversions, default 2. On weak devices, `1` helps |
| `PREVIEW_MEMORY_MB` | memory per conversion. The default is half of the memory, at least 1024 and at most 4096 |
| `UPDATE_CHECK` | `0` switches off the daily check for new versions |

## Android app and API

A dedicated Android app is planned: **STL-Lotse App**

You create the access for it under **Settings → Apps & API**. Use a separate token for each device, then you can revoke it individually. A token is valid for 90 days unless you choose otherwise. A new password revokes all tokens of the user.

![API token with QR code](bilder/einstellungen-api.png)

For your own scripts: all calls start with `/api/v1`, the full description is on your server at `/api/openapi.json`.

```bash
curl -H "Authorization: Bearer sc_YOUR_TOKEN" "http://<server-address>:8095/api/v1/entries?q=vase"
```

| Call | Purpose |
|---|---|
| `POST /app-login` | exchange name and password for a token, valid for 90 days |
| `GET /folders`, `GET /folders/{id}` | libraries, folder contents with description |
| `GET /entries?q=…&ext=.stl&projects=true` | search and filters, page by page |
| `GET /entries?material=PETG&max_time=7200` | filter by material and print time in seconds, also `min_time` |
| `GET /materials` | available materials with counts, with `under` only inside one folder |
| `GET /files/{id}/thumb`, `/geometry`, `/raw`, `/download` | preview image, 3D data, file |
| `GET /files/{id}/print`, `/plates/{n}` | print details, image of a build plate |
| `PUT /folders/{id}/description` | save the description (token with write permission) |
| `PUT` and `DELETE /favorites/{id}` | favourites |
| `GET` and `PUT /tags`, `PUT /printed` | tags and print mark, up to 500 entries at once (changes need write permission) |
| `GET /duplicates` | files with the same content |

Users, libraries and tokens can only be managed in the browser, not with a token.

## Troubleshooting

| Problem | Solution |
|---|---|
| Container does not start, “unable to open database file” | The data belongs to a different user, for example because `user` was changed later. Enter the original number again. |
| My folder is not listed | It is not shared, see step 2. Then run `docker compose up -d`. Otherwise the user from `user` lacks read permission. |
| Description cannot be saved | The user from `user` is not allowed to write to the folder, or it is mounted with `:ro`. |
| New files are missing | Click the arrow icon at the top to rescan the folders. |
| “… could not be read and were skipped” | **Settings → System** lists the affected files. Often they exist only in the cloud (OneDrive, iCloud): set them to always stay on the device. |
| Preview takes long to load | The first time, the 3D data is being prepared, after that it is fast. |
| “Importing to Orca Slicer failed” in Anycubic Slicer Next | The slicer could not load the file. Update to version 1.7.4 or later and open STL-Lotse via the IP address of the server. Under **Settings → System**, no outdated address for slicers may be entered. |
| Import in Creality Print failed | Open STL-Lotse via `http://` and the IP address of the server. Otherwise download the file and open it in Creality Print. |
| Slicer does not open | The slicer must be installed on this computer. For OrcaSlicer, enable the link association, for Anycubic Slicer Next, run the [command](#viewing-a-model-and-opening-it-in-the-slicer) once. |
| Slicer opens but loads nothing | The computer cannot reach the server at this address. Enter the right one under **Settings → System**. |
| “could not find an available … address pool” at startup | Docker has no free networks left. Add the line `network_mode: bridge` to the `docker-compose.yml`. |

`docker logs stl-copilot` shows the messages of the container.

## For developers

Python with FastAPI and SQLite, the interface is plain JavaScript with three.js and needs no build step.

Build the image yourself: `docker build -t stl-copilot .`

The parts for the Windows program are under [Windows](https://github.com/ossilampe/Windows/tree/main/STL-Copilot).

```bash
pip install -r requirements.txt pytest httpx
python -m pytest tests
DATA_DIR=./daten LIBRARY_ROOT=/path uvicorn app.main:app --port 8095
```

## License

STL-Lotse is licensed under the [GNU AGPL-3.0](LICENSE). You may use, modify and share the code. If you share a modified version or offer it to others over a network, its source code must also be open under the AGPL-3.0.

three.js is included under the MIT license, see `app/static/vendor`.
