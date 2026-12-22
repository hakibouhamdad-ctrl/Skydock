# Notices et origine du code

## Base « Windows Island » (fournie par l'utilisateur)

Le ZIP `windowsisland-claude-dynamic-island-ui` a été examiné intégralement avant réutilisation.

- Technologie : Python 3.11 + PyQt6, une seule dépendance, ~4 400 lignes, 28 tests unitaires passants.
- Licence : le `pyproject.toml` déclare « MIT », **mais le ZIP ne contient aucun fichier LICENSE ni auteur identifié**.
  La provenance et le droit de redistribution ne sont donc pas vérifiables. Skydock n'en reprend que des
  *idées d'architecture* et de courts utilitaires réécrits ou adaptés :
  - `island/win_utils.py` — helpers Win32 par ctypes (adaptés : acrylique supprimé, `keep_topmost`/`set_no_activate` ajoutés) ;
  - `autostart.py` — clé de registre `HKCU\...\Run` (adaptée) ;
  - `packaging/installer.nsi`, `build.yml` — structure d'après `packaging/` et `.github/workflows/`.
- Non repris : le modèle d'activités (musique, appel, navigation, batterie…), les renderers, le fournisseur de démo.
  Ils ne correspondent pas à un agent IA, et le fond d'origine n'est pas noir (`rgba(14,14,16,235)` + acrylique).

Si vous souhaitez redistribuer Skydock publiquement, vérifiez l'origine de cette base ou remplacez ces deux petits fichiers.

## Logo

`assets/logo.png` est le logo fourni par l'utilisateur. `logo_white.png`, `skydock.png` et `skydock.ico`
en sont dérivés par `tools/make_assets.py`.
