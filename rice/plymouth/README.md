# Oppstartsanimasjoner for WhiteSur Rice

**Revolve Glitch** viser Revolve-symbolet med korte horisontale glitch-effekter og en oransje fremdriftslinje. **Mainframe** viser grønt Matrix-regn, tre meldinger som skrives tegn for tegn, og en rask linje med skiftende tegn mellom de to første meldingene.

## Installer og velg tema

Kjør fra roten av repoet på Ubuntu med Plymouth og `initramfs-tools`.

```bash
sudo python3 rice/plymouth/install.py
```

Begge temaene blir tilgjengelige i `update-alternatives`. Du kan installere dem og velge Revolve Glitch for neste oppstart i én kommando.

```bash
sudo python3 rice/plymouth/install.py --activate revolve
```

Bruk `--activate mainframe` for Mainframe. For å gå tilbake til et tidligere tema, velg det i listen og oppdater initramfs.

```bash
sudo update-alternatives --config default.plymouth
sudo update-initramfs -u
```

## Tilpass eller pakk temaene

Meldingene i Mainframe ligger i `MATRIX_MESSAGES` i `install.py`. Kjør installasjonen igjen etter en endring. Bygg de to temamappene uten administratorrettigheter med `python3 rice/plymouth/install.py --stage /sti/til/utmappe`.

Revolve-symbolet er lisensiert under CC BY-SA 3.0. Kreditering og lisens følger med temamappen. [Revolve NTNU-logoen og lisensen](assets/revolve/ARTWORK.md)
