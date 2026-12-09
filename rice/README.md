# WhiteSur Rice

Dette er en testbygging av WhiteSur for Ubuntu 24.04 og GNOME 46. Den bygger `WhiteSur-Rice-Light` og `WhiteSur-Rice-Dark` for GTK 3 og GTK 4. Bakgrunnene pakkes ved siden av temaene. Hvert motiv får én oppføring i GNOME med en lys og en mørk bildefil.

## Bygg en forhåndsvisning

Kjør `bash rice/build-preview.sh` fra roten av repoet. Bygget bruker `bwrap`, `sassc`, `glib-compile-resources` og `xmllint`. Skriptet kopierer de fire Nord-bildene fra den lokale samlingen. Angi mappen med bildene som argument hvis de ligger et annet sted.

Resultatet ligger under `.build/preview.*/share` og er klart for isolert testing. Skriptet bygger kun til prosjektmappa. Utseendeinnstillinger, aktive temaer, ikoner og pekere styres fortsatt av den vanlige GNOME-økta.
