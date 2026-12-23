# WhiteSur Rice

Dette er Ubuntu Rice-oppsettet for Ubuntu 24.04 og GNOME 46. Grenen `main` eier GTK 3-/GTK 4-temaene, installasjonen, automatisk lys/mørk-bytte, bakgrunnsparene og skjermvalget for docken.

## Installer eller oppdater

Kjør i GNOME-sesjonen som vanlig bruker:

```bash
git switch main
git pull --ff-only origin main
bash rice/install.sh
```

Manglende byggeverktøy og Plymouth-pakker installeres med apt/sudo. Skrivebordstemaene installeres i brukerens mapper; boot- og GDM-temaene installeres i systemet med sudo når de trenger oppdatering. Skriptet bygger først i en midlertidig arbeidsmappe og kontrollerer begge GTK-temaene før det erstatter filer. Uendret Git-revisjon og eksisterende GTK-installasjon hoppes over; `bash rice/install.sh --force` installerer på nytt.

[Dotfiles](https://github.com/mariusvestol/dotfiles) henter denne grenen og kaller `rice/install.sh` når `./update.sh` eller `./update.sh --only rice` kjøres. Endringer i utseendet skal pushes hit; det trengs ingen tilsvarende endring i dotfiles. Ingen tidsstyrt bakgrunnsoppdatering er aktivert.

Eldre dotfiles-installasjoner på `ubuntu-rice` flyttes automatisk til `main` etter `git pull --ff-only` i dotfiles og neste `./update.sh`. Lokale endringer og egne commits overskrives ikke.

## Lys og mørk modus

`whitesur-rice-theme.service` følger GNOMEs utseendevalg og velger `WhiteSur-Rice-Light` eller `WhiteSur-Rice-Dark`. På Ubuntu 24.04 kan du la Innstillinger stå åpent mens du bytter modus. Inaktive vindusknapper i Chromes systemtittellinje bruker lys grå i lys modus og mørkere grå i mørk modus.

Ved oppgradering tar installasjonen sikkerhetskopi av Rice sine gamle GTK 4-importer og fjerner dem. Egne CSS-regler beholdes. GTK laster nå WhiteSur som navngitt tema. Når libadwaita 1.5 ber om det lyse eller mørke stilarket, peker en GLib-ressursoverstyring i `environment.d/80-whitesur-rice.conf` til den tilsvarende WhiteSur-varianten. Innstillinger som allerede kjørte med gammel CSS, kan trenge å åpnes én gang etter oppgraderingen. Ved neste innlogging får også programmer startet direkte fra GNOME Shell det nye miljøet.

WhiteSur Nord, Mojave Nord, Nordbuer, Kobberspor, Basalt og Kretslinjer vises som egne valg i GNOME. Velg motiv én gang, så følger lys og mørk variant GNOMEs utseendevalg. Installasjonen beholder valgt motiv.

Nordbuer har samme Myk kile-motiv i 16:9 (7680 × 4320) og 32:9 (15360 × 4320). Velg **Nordbuer 32:9** under **Settings → Appearance** for et helbilde på ultrabredskjermen og et tilsvarende midtutsnitt på laptopen. Kobberspor har et eget **32:9**-valg i 5120 × 1440.

## Farger i hurtiginnstillingene

Rice aktiverer `preserve-shell-theme` når Blur my Shell støtter det. Da
følger Wi-Fi, Bluetooth og de andre bryterne samme temafarge som volum og
lysstyrke. Yaru bruker en litt mørkere oransje bak hvit knappetekst.
Innstillingen gjelder også kontrollene i andre GNOME-menyer og dialoger.
Uskarpheten beholdes. Før endringen lagres de tidligere menyinnstillingene
i `gnome/popup.dconf` i sikkerhetskopien.

## Programvelger og skjermindikatorer

På GNOME 46 installerer Rice `switcher@whitesur-rice`. Logg ut og inn én gang
ved første installasjon. **Super + Tab** (programmer) og **Alt + Tab** (vinduer)
følger deretter lys og mørk modus automatisk. Det valgte elementet markeres på en
felles, halvtransparent bakgrunn. GNOME Shell bytter stilark selv. Blur my Shell
kan gi bakgrunnen uskarphet hvis utvidelsen er aktiv.

Når Blur my Shell gir volum- og lysstyrkeindikatoren en lys bakgrunn,
bruker Rice mørke ikoner og nivåstreker. Hurtiginnstillingene beholder
systemets farger.

## Minimering av vinduer

På GNOME 46 bruker `motion@whitesur-rice` en mykere start og stopp når
vanlige vinduer minimeres og hentes tilbake. Animasjonen tar normalt 300 ms.
GNOME styrer hvor vinduet går, og valget om å slå av animasjoner respekteres.
Logg ut og inn etter installasjon. Du kan gå tilbake til standardbevegelsen
med `gnome-extensions disable motion@whitesur-rice`.

## Dock

Dash to Dock og Ubuntu Dock følger skjermen du velger som **Primary Display** under **Settings → Displays**. Rice setter skjermvalget ved installasjon og oppdatering. Det tidligere skjermvalget lagres med de øvrige dockinnstillingene i `gnome/dash-to-dock.dconf` i sikkerhetskopien når skjermvalget endres.

## Music i hurtiginnstillingene

Rice installerer `music@whitesur-rice` for GNOME 46. **Logg ut og inn én gang**
etter installasjon. Velg en sang, radiokanal eller lydbok i
[Music](https://github.com/mariusvestol/gnome-music) og åpne lydmenyen øverst
til høyre. Pilen åpner Music. Hold pekeren over høyttaleren for å justere
appvolumet, eller klikk på den for å dempe lyden. Trykk på hastigheten for å
velge tempo på lydbøker.

Med `control-center@dotfiles` ligger avspillingsknappene under omslaget og
tittelen. Da beholder menyen samme bredde med og uten minispilleren.

Spilleren bruker menyens bakgrunn og tekstfarge i lys og mørk modus.
Fremdriftslinjen og volumkontrollen følger aksentfargen i Music. Utvidelsen
bruker MPRIS for `org.gnome.Music.Mod`. Den starter ingen programmer og gjør
ingen nettverkskall. Når menyen lukkes, slipper den omslaget, stopper tidsuret
og kobler fra D-Bus-signalene. Uten et valgt spor er spilleren skjult.

Favorittknappen, direktebilder fra radio og kapittel med valgfri tekst
bruker i tillegg `org.gnome.Music.MiniPlayer` i Music. Tekstknappen vises
når leseren eller minispilleren har teksten lastet. Stasjonsbildet eller
radioikonet brukes når låtbildet mangler.

For en ny Music-installasjon uten dette grensesnittet følger
[`music-mini-player.patch`](music-mini-player.patch) med for Music-revisjon
`b489e2b`. Rice endrer aldri Music-repoet automatisk. Kjør fra roten av
Rice-repoet hvis du vil legge til grensesnittet i en separat Music-klone,
og åpne deretter Music på nytt.

```bash
music="$HOME/gnome-music"
git -C "$music" apply --check "$PWD/rice/music-mini-player.patch" &&
    git -C "$music" apply "$PWD/rice/music-mini-player.patch"
```

Hvis grensesnittet allerede finnes, kan du hoppe over dette. Du kan slå
av kortet med `gnome-extensions disable music@whitesur-rice`. Som for de
andre Rice-utvidelsene vil neste Rice-installasjon aktivere det igjen.

### Mørke felt i toppanelet

[Blur my Shell 80](https://github.com/aunetx/blur-my-shell/issues/1369) kan
tegne deler av toppanelet feil etter innlogging. [Dotfiles](https://github.com/mariusvestol/dotfiles)
inkluderer rettelsene for versjon 80 i `./setup.sh --only dock`.
Hvis det fortsatt dukker opp firkanter
rundt klokka eller ikonene, kan du slå uskarphet for toppanelet av og på igjen
i Blur my Shell. Det hjelper i den aktive økten. For en varig løsning, bruk
en utgave som inneholder rettelsene for
[synlighet](https://github.com/aunetx/blur-my-shell/pull/1375) og
[plassering](https://github.com/aunetx/blur-my-shell/pull/1395).

## Mikrofon i hurtiginnstillingene

`rice/install.sh` og dotfiles sitt `./update.sh` installerer og aktiverer nå
`default-microphone@whitesur-rice` automatisk på GNOME 46. Mikrofonknappen og
skyveren følger WirePlumbers aktive standardinngang. Pakken `pipewire-bin`
installeres hvis den mangler; `pw-metadata` følger enhetsbyttene, mens GNOME
håndterer volum og demping.

**Logg ut og inn én gang ved første installasjon eller oppdatering av utvidelsen.**
Aktiveringen er allerede lagret, så ingen egen `gnome-extensions enable`-kommando trengs.
Andre utvidelser beholdes. Endrede filer og tidligere utvidelsesvalg sikkerhetskopieres;
valgene ligger i `gnome/microphone-extensions.dconf` i sikkerhetskopien.
Gjenta oppdateringen for å reparere en manglende eller deaktivert mikrofonutvidelse,
også når selve temaet er uendret. Andre GNOME-versjoner hoppes over med beskjed,
og GNOMEs globale bryter for brukerutvidelser overstyres ikke.

## Bluetooth-stereo

Hver installasjon og oppdatering sjekker tilkoblede Bluetooth-lydkort i PipeWire.
Når et paret headset annonserer A2DP-støtte, men stereoprofilen mangler eller er
utilgjengelig, forsøker skriptet å koble til bare denne profilen med
[BlueZ `ConnectProfile`](https://bluez.readthedocs.io/en/latest/device-api/).
Resultatet kontrolleres i PipeWire før skriptet melder at stereo er tilgjengelig.

En tilgjengelig stereoprofil og et manuelt avslått lydkort beholdes. En valgt
HFP-profil overstyres ikke når stereo allerede er tilgjengelig.
Reparasjonen utsettes hvis et program bruker mikrofonen. Det endres ingen
standardmikrofon, høyttaler, kodek, volum, paring eller permanent WirePlumber-policy;
lydtjenestene og Bluetooth-adapteren startes ikke på nytt. Mus og tastaturer berøres ikke.
Frakoblede enheter, manglende Bluetooth og midlertidige tilkoblingsfeil stopper ikke
resten av oppdateringen. Dette er en sjekk ved oppdatering, ikke en bakgrunnstjeneste:
koble til headsettet og kjør `./update.sh --only rice` igjen hvis stereo fortsatt mangler.

## Google Chrome og Slack

Chrome settes automatisk til GTK-tema, systemets lys/mørk-modus og GNOMEs tittellinje med vindusknappene over fanene. Dermed bruker Chrome det aktive WhiteSur Rice-temaet. Dette gjelder den vanlige Google Chrome deb-installasjonen og profilene `Default` og `Profile *`.

Chrome og Slack startes med `--ozone-platform=x11` i GNOME når en X-skjerm er tilgjengelig. På Wayland bruker de Xwayland, slik at tittellinjen får samme WhiteSur-ramme som på X11, uten Chromiums blå reserveramme. Xwayland installeres automatisk hvis det mangler; selve GNOME-sesjonen endres ikke. Vindusknappene settes til lukk, minimer og maksimer på venstre side, også ved en vanlig oppdatering. Tidligere knapperekkefølge sikkerhetskopieres. Dette gjelder deb-installasjonene; Flatpak/Snap-startfiler endres ikke.

Slack får også sitt eget **Preferences → Appearance → Color Mode → System** aktivert. Dette styrer innholdet i Slack, i tillegg til GNOME-tittellinjen. Hjelperen setter bare `settings.systemThemeSyncEnabled` og `settings.userChoices.systemThemeSyncEnabled` i `~/.config/Slack/storage/root-state.json`. Andre valg, innlogginger og arbeidsområder beholdes. Opprinnelig fil sikkerhetskopieres privat under `~/.local/state/whitesur-rice/backups/slack-*/`; profilen endres bare når Slack er helt avsluttet. En åpen eller låst profil venter til neste oppstart fra docken/appmenyen. Nye profiler kan få valget før første oppstart. Ugyldige, symlenkede eller samtidig endrede profiler og en administrert policy som slår av synkronisering beholdes. Innstillingen er verifisert med Slack 4.53.292 på Linux; Slack kan endre det interne lagringsformatet i senere versjoner.

Hvis Chrome er åpen under oppdateringen, avslutt Chrome helt via menyen **Avslutt**, og åpne den fra docken eller appmenyen. Profilfiler endres bare når Chrome ikke har en profillås. En lokal `google-chrome.desktop` bruker en hjelper før oppstart; samme app-ID, lenkeåpning og inkognito bevares. Nye profiler som opprettes inne i Chrome, konfigureres ved neste fulle oppstart. Egne `--user-data-dir`-profiler holdes utenfor.

Utseendevalgene erstatter Chromes valgte profiltema. Andre profilinnstillinger bevares, og opprinnelig `Preferences` sikkerhetskopieres lokalt med private filrettigheter under `~/.local/state/whitesur-rice/backups/chrome-*/`. Disse filene skal ikke legges i Git. For oppstart direkte fra terminalen kan samme hjelper brukes:

```bash
python3 ~/.local/bin/whitesur-rice-chrome.py --launch /usr/bin/google-chrome-stable
python3 ~/.local/bin/whitesur-rice-chrome.py --launch-slack /usr/bin/slack
```

Integrasjonen oppdateres også når temabyggingen hoppes over, slik at senere Chrome-/Slack-installasjon og endrede system-snarveier blir fanget opp av `./update.sh --only rice`. Etter første oppdatering må også Slack avsluttes helt og åpnes fra appmenyen/docken for å bruke det nye oppsettet. Fjerning av `~/.local/share/applications/google-chrome.desktop` eller `slack.desktop` gjenoppretter den aktuelle systemoppstarteren; neste Rice-oppdatering installerer integrasjonen igjen.

Preferansene følger Chromium-kildene for [GTK-systemtema](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/ui/color/system_theme.h), [profilinnstillinger](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/chrome/common/pref_names.h) og [systemets fargemodus](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/chrome/browser/themes/theme_service_aura_linux.cc). Chrome administrert med en organisasjons temapolicy kan overstyre disse lokale valgene.

## Innloggingsskjermen (GDM)

GDM viser brukervalg og passordfelt **før innlogging**. Den bruker et eget systemtema og leser ikke GTK-temaet i brukerens hjemmemappe. Rice-oppdateringen bygger et eget GDM-tema fra `WhiteSur-Rice-Dark`, med mørke kontroller og skjult Ubuntu-logo. **Bakgrunnen følger bakgrunnsvalget ditt i GNOME**, inkludert bildet for aktiv lys/mørk-modus. WhiteSur Nord brukes som reserve inntil første synkronisering.

Temaets faste bilder pakkes i en kontrollert ressursfil. Den installeres i `/usr/local/share/whitesur-rice/gdm/` og velges via Ubuntus `gdm-theme.gresource`-alternativ (eldre `gdm3-theme.gresource` støttes også). Yaru-filer og tidligere temafiler overskrives ikke. Gjeldende temavalg lagres i `/var/lib/whitesur-rice/gdm.json` for tilbakeføring. Oppsettet er laget for Ubuntu 24.04 / GNOME 46.

Første oppdatering oppretter en egen bildemappe med sudo. Deretter følger brukertjenesten `whitesur-rice-background.service` endringer i bakgrunn og fargemodus uten flere passordspørsmål. Den lager en PNG-kopi av valgt bakgrunn i `/var/lib/whitesur-rice/login-backgrounds/<uid>/background.png`, som GDM kan lese også før hjemmemappen er tilgjengelig. Bare den avgrensede bildemappen eies av brukeren; tjenesten kjører uten root og endrer ingen systeminnstillinger. Personlige bilder legges ikke i Git.

Tjenesten bruker GNOMEs bildeplassering og bakgrunnsfarger. Manglende eller ugyldige bilder beholder siste fungerende innloggingsbakgrunn. XML-lysbildefremvisninger eksporteres som et øyeblikksbilde ved valg eller modusbytte. GDM er felles for maskinen og følger brukeren som sist aktiverte Rice-temaet med sudo. Kopien bevares gjennom utlogging og omstart. Revolve Glitch-animasjonen fortsetter å være et eget Plymouth-tema.

Status og manuell synkronisering:

```bash
systemctl --user status whitesur-rice-background.service
python3 ~/.local/bin/whitesur-rice-background.py
```

`./update.sh --only rice` i dotfiles aktiverer dette med sudo ved første installasjon eller endringer. Uendret GDM-tema hoppes over. Innloggingsskjermen startes ikke på nytt av skriptet, fordi det ville avslutte skrivebordsøkten. Etter vellykket aktivering vises temaet når GDM starter igjen, for eksempel etter en omstart.

Et ferdig bygg kan kontrolleres uten administratorrettigheter:

```bash
python3 rice/gdm.py --build ~/.local/share/themes/WhiteSur-Rice-Dark/gnome-shell --output .build/rice-gdm.gresource
python3 rice/gdm.py --check .build/rice-gdm.gresource
```

Sjekken returnerer 1 når ressursen ennå ikke er installert og valgt. For å gjenopprette tidligere systemtema:

```bash
sudo python3 rice/gdm.py --restore
```

Neste vanlige Rice-oppdatering velger Rice igjen. Hvis en aktivering feiler, tilbakeføres ressursfilen og temavalget. Autoinnlogging og autentiseringsinnstillinger endres ikke.

## Oppstartsanimasjoner

**Revolve Glitch velges som standard** av installasjonen og dotfiles-oppdateringen. Mainframe registreres også og kan velges manuelt. Boot-temaene kontrolleres ved hver oppdatering; uendrede filer og riktig standardvalg utløser verken sudo eller ny bygging av initramfs. [Installasjon, temavalg og tilbakeføring](plymouth/README.md)

## Sikkerhetskopi

Erstattede filer og GNOME-innstillinger ligger i `~/.local/state/whitesur-rice/backups/<tidspunkt>-<prosess>/` (eller `XDG_STATE_HOME`). Absolutte filstier bevares under backupmappen. Før manuell tilbakeføring, stopp temabytte med `systemctl --user disable --now whitesur-rice-theme.service`. Last tilbake `gnome/interface.dconf` til `/org/gnome/desktop/interface/` og `gnome/background.dconf` til `/org/gnome/desktop/background/` med `dconf load`, og kopier tilbake ønskede filer.

Hvis en nødvendig installasjonsmappe, for eksempel `gnome-background-properties`, finnes som en vanlig fil eller en ødelagt symlenke, sikkerhetskopieres den før en mappe opprettes. Fungerende symlenker til mapper beholdes. Filer som symlenker peker på, endres ikke når selve lenken erstattes.

## Bygg en forhåndsvisning

Kjør `bash rice/build-preview.sh` fra roten av repoet. Bygget bruker `sassc`, `glib-compile-resources` og `xmllint`. Bakgrunnsparene følger med i `rice/wallpapers`. Du kan angi en annen mappe for WhiteSur Nord- og Mojave Nord-bildene som argument.

Bubblewrap brukes hvis det finnes og kan starte. Hvis systemet avviser for eksempel `loopback: Failed RTM_NEWADDR` eller oppsett av bruker-ID-er, bruker bygget en vanlig brukerprosess med kildekopi, midlertidig hjem, eget arbeidsområde og et rent miljø uten kobling til skrivebordsøkta. Dette er ikke en OS-sandkasse. Det endrer ikke AppArmor eller sysctl og kjører ikke kompileringen med sudo. Bubblewrap er valgfritt. Faktiske kompileringsfeil stopper fortsatt installasjonen.

Resultatet ligger under `.build/preview.*/share` og er klart for isolert testing. Skriptet bygger kun til prosjektmappa. Utseendeinnstillinger, aktive temaer, ikoner og pekere styres fortsatt av den vanlige GNOME-økta.

`python3 rice/check.py` tester installasjon, sikkerhetskopi, bakgrunnspar og begge utseendemoduser i et midlertidig hjem med egen D-Bus-økt. Den endrer ikke skrivebordet ditt.
`python3 rice/check-build.py` tester avvist Bubblewrap, midlertidige byggestier og håndtering av kompileringsfeil.
`python3 rice/check-chrome.py` tester profilbevaring, sikkerhetskopier, åpne/låste profiler, første oppstart, Chrome-/Slack-rammer på X11/Wayland og faktisk parsing av snarveier med lenker, inkognito og mellomrom/spesialtegn i hjemmemappen. Testen bruker `python3-gi`, `desktop-file-validate` og `dbus-run-session`, og åpner ikke nettleseren din.

`GIO_USE_VFS=local dbus-run-session -- gjs -m rice/check-music.js` tester
tilkobling, avspilling, spoling, volum og opprydding med en simulert spiller.

`python3 rice/check-audio.py` tester installasjon av GNOME-utvidelsene, sikkerhetskopier,
gjentatte oppdateringer og aktivering i en midlertidig hjemmemappe og egen D-Bus-sesjon.
Bluetooth testes med simulerte PipeWire-/BlueZ-data, inkludert manglende stereo,
mikrofonbruk, frakobling og feil. Ingen ekte lydenheter eller lydtjenester endres av testene.
`python3 rice/check-plymouth.py` tester Revolve som standard, oppdatering av boot-temaer, uendrede installasjoner og tilbakeføring ved feil uten å endre systemets oppstartsfiler.
`python3 rice/check-gdm.py` bygger og validerer GDM-ressursen og tester temavalg, oppdatering og tilbakeføring i midlertidige mapper. Den bruker ikke sudo og starter ikke GDM på nytt.
`python3 rice/check-background.py` tester bildeeksport, lys/mørk-valg, manglende filer, filrettigheter og reelle innstillingsendringer mot en bakgrunnstjeneste i en isolert D-Bus-økt. Den endrer ikke dine bakgrunnsinnstillinger.
