# WhiteSur Rice

Dette er Ubuntu Rice-oppsettet for Ubuntu 24.04 og GNOME 46. Grenen `main` eier GTK 3-/GTK 4-temaene, installasjonen, automatisk lys/mørk-bytte og bakgrunnsparene. Ikoner, pekere og dock endres ikke av dette repoets installasjon.

## Installer eller oppdater

Kjør i GNOME-sesjonen som vanlig bruker:

```bash
git switch main
git pull --ff-only origin main
bash rice/install.sh
```

Manglende byggeverktøy installeres med apt/sudo. Resten installeres i brukerens mapper. Skriptet bygger først i en midlertidig arbeidsmappe og kontrollerer begge temaene før det erstatter filer. Uendret Git-revisjon og eksisterende installasjon hoppes over; `bash rice/install.sh --force` installerer på nytt.

[Dotfiles](https://github.com/mariusvestol/dotfiles) henter denne grenen og kaller `rice/install.sh` når `./update.sh` eller `./update.sh --only rice` kjøres. Endringer i utseendet skal pushes hit; det trengs ingen tilsvarende endring i dotfiles. Ingen tidsstyrt bakgrunnsoppdatering er aktivert.

Eldre dotfiles-installasjoner på `ubuntu-rice` flyttes automatisk til `main` etter `git pull --ff-only` i dotfiles og neste `./update.sh`. Lokale endringer og egne commits overskrives ikke.

## Lys og mørk modus

`whitesur-rice-theme.service` følger GNOMEs utseendevalg og velger `WhiteSur-Rice-Light` eller `WhiteSur-Rice-Dark`. GTK 4-overstyringen importerer CSS via absolutt fil-URI, slik at temabildene finnes også når hjemmemappen inneholder mellomrom. Noen åpne GTK 4-/libadwaita-apper må startes på nytt for å lese ny CSS. Flatpak-apper med egen sandkasse er ikke konfigurert av denne installasjonen.

WhiteSur Nord og Mojave Nord vises som to valg i GNOME. Velg motiv én gang: hver oppføring peker på både lys og mørk bildefil. Installasjonen beholder valgt Nord-motiv og lar andre egendefinerte bakgrunner stå.

## Sikkerhetskopi

Erstattede filer og GNOME-innstillinger ligger i `~/.local/state/whitesur-rice/backups/<tidspunkt>-<prosess>/` (eller `XDG_STATE_HOME`). Absolutte filstier bevares under backupmappen. Før manuell tilbakeføring, stopp temabytte med `systemctl --user disable --now whitesur-rice-theme.service`. Last tilbake `gnome/interface.dconf` til `/org/gnome/desktop/interface/` og `gnome/background.dconf` til `/org/gnome/desktop/background/` med `dconf load`, og kopier tilbake ønskede filer.

Hvis en nødvendig installasjonsmappe, for eksempel `gnome-background-properties`, finnes som en vanlig fil eller en ødelagt symlenke, sikkerhetskopieres den før en mappe opprettes. Fungerende symlenker til mapper beholdes. Filer som symlenker peker på, endres ikke når selve lenken erstattes.

## Bygg en forhåndsvisning

Kjør `bash rice/build-preview.sh` fra roten av repoet. Bygget bruker `sassc`, `glib-compile-resources` og `xmllint`. De fire Nord-bildene følger med i `rice/wallpapers`; en annen bildemappe kan angis som argument.

Bubblewrap brukes hvis det finnes og kan starte. Hvis systemet avviser for eksempel `loopback: Failed RTM_NEWADDR` eller oppsett av bruker-ID-er, bruker bygget en vanlig brukerprosess med kildekopi, midlertidig hjem, eget arbeidsområde og et rent miljø uten kobling til skrivebordsøkta. Dette er ikke en OS-sandkasse. Det endrer ikke AppArmor eller sysctl og kjører ikke kompileringen med sudo. Bubblewrap er valgfritt. Faktiske kompileringsfeil stopper fortsatt installasjonen.

Resultatet ligger under `.build/preview.*/share` og er klart for isolert testing. Skriptet bygger kun til prosjektmappa. Utseendeinnstillinger, aktive temaer, ikoner og pekere styres fortsatt av den vanlige GNOME-økta.

`python3 rice/check.py` tester installasjon, sikkerhetskopi, bakgrunnspar og begge utseendemoduser i et midlertidig hjem med egen D-Bus-økt. Den endrer ikke skrivebordet ditt.
`python3 rice/check-build.py` tester avvist Bubblewrap, midlertidige byggestier og håndtering av kompileringsfeil.
