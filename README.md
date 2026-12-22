# Skydock

Assistant IA desktop pour **Windows 11** : il observe l'écran, comprend ce qui s'y passe, pilote la souris et le clavier,
vérifie le résultat de ses actions, et continue de travailler en arrière-plan derrière une **Dynamic Island noire**.

## Fonctionnalités
| Domaine | Ce que fait réellement Skydock |
|---|---|
| **Dynamic Island** | Pilule noire pure (`#000000`), 7 états animés (Prêt, Écoute, Réflexion, Travail, Pause, Succès, Erreur), expansion au clic avec saisie d'instruction, micro, Pause/Reprendre, Stop, paramètres rapides, confirmation Autoriser/Refuser, indicateur d'observation. Déplaçable, multi-écran, 4 presets, personnalisation complète avec aperçu en direct. |
| **Fenêtre principale** | Accueil, Assistant (conversation + captures de l'agent), Tâches, Modèles IA, Paramètres (14 sections), Historique. Assistant de premier lancement en 7 étapes. |
| **IA — Ollama** | Détection automatique, liste des modèles installés, capacité vision lue dans `/api/show` (jamais devinée), état « en mémoire ». |
| **IA — API** | OpenAI, Anthropic (Claude), OpenRouter, Gemini (compatible OpenAI), personnalisé. Clé chiffrée par Windows (DPAPI), jamais en clair ni dans les journaux. |
| **Vision honnête** | Un modèle n'est utilisable que si sa vision est *déclarée* par ses métadonnées (Ollama) ou *vérifiée* par un test réel (deux images de couleurs aléatoires). Les modèles textuels sont signalés comme tels. |
| **Computer Use** | Boucle OBSERVATION → ANALYSE → PLANIFICATION → ACTION → VÉRIFICATION. Clic, double-clic, clic droit, saisie, raccourcis, défilement, ouverture d'application, mise au premier plan (SendInput, aucune dépendance). |
| **Sécurité** | Confirmation des actions sensibles, refus catégorique de `Ctrl+Alt+Suppr`, pause automatique si vous touchez la souris, arrêt d'urgence `Ctrl+Alt+X`, détection de boucle, limite d'étapes, journal de chaque action. |
| **Jamais de faux succès** | « Terminé » exige une seconde observation indépendante de l'écran final ; sinon la tâche est marquée non vérifiée ou échouée. |
| **Voix** | Faster-Whisper local (chargé à la demande), micro actif uniquement pendant l'écoute (visible dans l'Island), interruption d'un clic, réponse vocale facultative (synthèse Windows). |
| **Arrière-plan** | La croix masque la fenêtre : moteur, tâches et Island continuent. « Quitter complètement » (zone de notification) arrête proprement tout. Instance unique, démarrage avec Windows facultatif. |
| **Notifications** | Notifications Windows natives pour : tâche commencée/terminée/en pause, erreur, confirmation, modèle indisponible — chacune désactivable. |

## Prérequis
- Windows 11 (le code s'exécute ailleurs pour les tests, mais le contrôle du bureau est Windows uniquement).
- **Mode local** : [Ollama](https://ollama.com) lancé, avec un modèle vision installé (ex. `ollama pull llava` ou un modèle Qwen-VL / Gemma 3 / Llama 3.2 Vision). Les modèles ne sont **jamais** inclus.
- **Mode API** : une clé chez le fournisseur choisi. ⚠ Chaque étape envoie une capture de votre écran au fournisseur ; un accord explicite est exigé.
- **Voix** : composants `requirements-voice.txt` (inclus dans les exécutables du CI s'ils s'installent). Le modèle Whisper est téléchargé une fois à la première dictée.

## Lancer depuis les sources
```powershell
py -3.11 -m venv .venv ; .\.venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-voice.txt   # facultatif : commande vocale
python main.py
```

## Compiler avec GitHub Actions
`.github/workflows/build.yml` (runner Windows) : installe, compile, **lance 120+ tests**, construit le dossier PyInstaller, lance
`--self-test` sur l'exécutable produit, construit le portable (et le teste), construit l'installeur NSIS, puis publie
`Skydock-Setup` (`Skydock Setup.exe`), `Skydock-Portable` (`Skydock Portable.exe`), `Skydock-folder` et les rapports d'auto-test
comme artefacts de l'exécution GitHub Actions (pas comme Release GitHub). Le setup est installé en mode silencieux en CI et son
exécutable, ses ressources et ses raccourcis Bureau/menu Démarrer sont vérifiés avant la publication des artefacts.
Aucun Python n'est requis pour exécuter ces fichiers.

## Architecture
```
main.py
skydock/
  app.py                  instance unique, SkydockApp (tray, fenêtres), --self-test
  config.py               Settings (JSON atomique, valeurs bornées) + IslandConfig + presets
  core/                   engine (threads, Pause/Stop/confirmations) · agent (boucle Computer Use)
                          orchestrator · task_manager (SQLite) · background_service (arrêt d'urgence)
  ai/                     ollama_provider · api_provider · vision_capabilities · model_manager
  vision/                 screen_capture (mss) · screen_analyzer (changements) · screen_monitor (mode continu)
  computer_use/           input_backend (SendInput) · action_executor · window_manager
  security/               action_guard · api_key_storage (DPAPI)
  voice/                  microphone_manager · speech_recognition · speech_output · voice_service
  memory/                 conversation_manager (SQLite)
  island/                 dynamic_island · island_controller · island_customization · animations · win_utils
  interface/              main_window · dashboard · assistant · tasks · models_page · settings · history · onboarding
  tray/                   tray_manager
tests/  packaging/  docs/  tools/
```
Le moteur ne dépend d'aucun widget : fermer ou recréer la fenêtre principale n'interrompt aucune tâche.

## Tests : ce qui est vérifié, et ce qui ne l'est pas
**Automatisés (Qt hors écran, ~125 tests)** : configuration et presets, rendu de l'Island au pixel (fond noir pur, coins transparents), moteur
(Pause bloquante, Stop, confirmations, redémarrage), fournisseurs Ollama/OpenAI/Anthropic contre de vrais serveurs HTTP factices,
détection vision, boucle d'agent complète (observation → action → vérification, refus de confirmation, boucle, reprise manuelle, échec réseau),
garde-fou, voix (détection de fin de parole, micro relâché), orchestrateur de bout en bout, interface (pages, paramètres persistants,
fermeture/réouverture de la fenêtre avec tâche en cours, assistant de démarrage).

**Non vérifiés sur un vrai bureau Windows par le développement** (voir `docs/RECETTE_WINDOWS.md`) : `SendInput` réel et `SetCursorPos`, capture mss
réelle, DPI et multi-écran, comportement TOPMOST/focus, zone de notification et toasts, DPAPI, démarrage avec Windows, installeur NSIS,
empaquetage PyInstaller de faster-whisper, qualité de pilotage avec un vrai modèle vision.

## Limites connues
- La précision des clics dépend du modèle : les petits modèles locaux se trompent souvent de coordonnées. Skydock détecte l'absence d'effet à l'écran
  et le signale au modèle, mais ne peut pas rendre un mauvais modèle bon.
- Windows (UIPI) interdit de piloter une application lancée « en administrateur » si Skydock ne l'est pas.
- Un jeu en plein écran exclusif peut masquer l'Island.
- Mode API : les captures quittent votre PC (un indicateur et un accord explicite sont requis).
- Voix : empaquetage lourd, premier téléchargement du modèle Whisper requis.
