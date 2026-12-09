# Oppstartsanimasjoner for WhiteSur Rice

**Revolve Glitch** viser Revolve-symbolet med korte horisontale glitch-effekter og en oransje fremdriftslinje. **Mainframe** viser grønt Matrix-regn, tre meldinger som skrives tegn for tegn, og en rask linje med skiftende tegn mellom de to første meldingene.

## Installer og velg tema

**Revolve Glitch er standard.** Vanlig `bash rice/install.sh`, eller `./update.sh --only rice` i dotfiles, installerer nødvendige pakker, registrerer begge temaene og velger Revolve Glitch for neste oppstart.

Oppdateringen sammenligner de installerte filene med repoet og sjekker temavalget også når GTK-temaene allerede er oppdatert. Sudo og ny bygging av initramfs brukes bare når boot-oppsettet trenger endringer. Endringer i animasjonen følger dermed med neste Rice-oppdatering.

For å oppdatere bare boot-temaene, kjør fra roten av Rice-repoet på Ubuntu med Plymouth og `initramfs-tools`:

```bash
sudo python3 rice/plymouth/install.py
```

Dette velger Revolve Glitch som standard; `--activate revolve` kan også angis eksplisitt. Sjekk installasjonen uten sudo eller endringer i systemet:

```bash
python3 rice/plymouth/install.py --check
```

Sjekken returnerer 0 når filene og standardvalget er riktige, ellers 1. Bruk `--activate mainframe` for å velge Mainframe manuelt, eller `--register-only` for å registrere temaene og beholde gjeldende valg. Den vanlige Rice-oppdateringen velger Revolve igjen.

For å gå tilbake til et tidligere tema, velg det i listen og oppdater initramfs:

```bash
sudo update-alternatives --config default.plymouth
sudo update-initramfs -u
```

Hvis installasjonen feiler, tilbakeføres temamappene og det tidligere temavalget. Maskinen startes ikke automatisk på nytt.

## Tilpass eller pakk temaene

Meldingene i Mainframe ligger i `MATRIX_MESSAGES` i `install.py`. Kjør installasjonen igjen etter en endring. Bygg de to temamappene uten administratorrettigheter med `python3 rice/plymouth/install.py --stage /sti/til/utmappe`.

Revolve-symbolet er lisensiert under CC BY-SA 3.0. Kreditering og lisens følger med temamappen. [Revolve NTNU-logoen og lisensen](assets/revolve/ARTWORK.md)

`python3 rice/check-plymouth.py` tester standardvalg, endrede filer, gjentatt oppdatering og tilbakeføring ved feil i et midlertidig filsystem. Testene bruker ikke sudo og endrer ikke `/boot`.
