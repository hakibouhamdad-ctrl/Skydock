# Recette sur un vrai bureau Windows 11

Les tests automatisés ne couvrent pas ce qui dépend d'une vraie session Windows. Exécutez cette liste à la main et ne cochez
que ce que vous avez réellement constaté. Pour chaque échec, notez la version (À propos) et le journal (`%APPDATA%\Skydock\logs`).

## 0. Artefacts GitHub Actions
- [ ] Le workflow passe au vert ; les rapports `selftest-*.txt` indiquent `RESULTAT: OK` et `module faster_whisper: OK`.
- [ ] `Skydock Setup.exe` s'installe sans droits administrateur, crée le raccourci, se désinstalle (les données `%APPDATA%\Skydock` sont conservées).
- [ ] `Skydock Portable.exe` démarre sur une machine sans Python.

## 1. Dynamic Island
- [ ] Pilule **noire pure** en haut au centre (tester sur fond blanc), coins arrondis, sans liseré.
- [ ] Reste au-dessus d'une fenêtre maximisée ; un clic en mode compact ne vole pas le focus.
- [ ] Clic → expansion fluide ; saisie possible ; Échap / chevron → retour compact ; glisser-déposer + position restaurée au relancement.
- [ ] Échelle 125 % / 150 % nette ; deux écrans (index d'écran) ; débrancher un écran ne la perd pas.
- [ ] Presets, valeurs par défaut, OK / Annuler, aperçu de chaque état.
- [ ] « Toujours visible » décoché : disparaît au repos, réapparaît à l'activité.

## 2. Zone de notification et arrière-plan
- [ ] Menu : Ouvrir Skydock, Masquer/Afficher l'Island, Pause/Reprendre, Paramètres, Personnalisation, **Quitter complètement**.
- [ ] Fermer la fenêtre avec la croix : l'Island reste, une tâche en cours continue ; « Ouvrir Skydock » restaure la fenêtre à l'état courant.
- [ ] « Quitter complètement » : plus aucun `Skydock.exe` dans le Gestionnaire des tâches.
- [ ] Relancer Skydock pendant qu'il tourne : pas de 2ᵉ Island, la fenêtre de la 1ʳᵉ s'ouvre.
- [ ] Démarrage avec Windows (Paramètres › Démarrage) : lancement discret à l'ouverture de session.
- [ ] Toasts Windows : début, fin, pause, erreur, confirmation, modèle indisponible ; chacun désactivable.

## 3. IA
- [ ] Ollama lancé : détection automatique, modèles listés, libellé de vision cohérent avec `ollama show <modèle>`.
- [ ] Un modèle texte est marqué « Texte uniquement » et refusé pour piloter l'écran.
- [ ] « Tester la vision » : réussit sur un vrai modèle vision, échoue sur un modèle texte.
- [ ] Ollama arrêté : message clair, aucune tâche simulée.
- [ ] Mode API : clé enregistrée (masquée), test de connexion, test de vision, accord d'envoi de captures requis ; la clé est absente de `skydock.log` et de `secrets.json` en clair.

## 4. Vision et Computer Use (avec un vrai modèle vision)
- [ ] « Analyser l'écran » décrit correctement le bureau ; l'indicateur d'observation apparaît pendant la capture.
- [ ] « Ouvre le Bloc-notes et écris bonjour » : fenêtre ouverte, texte saisi, tâche marquée **vérifiée**.
- [ ] Clics précis sur 2 écrans et à 125 %/150 % (coordonnées capture → écran).
- [ ] Action sensible (ex. Alt+F4) : confirmation dans l'Island **et** dans l'Assistant ; Refuser bloque l'action.
- [ ] Bouger la souris pendant une tâche : pause automatique ; Reprendre continue.
- [ ] Stop (Island, Assistant, tray) et `Ctrl+Alt+X` arrêtent immédiatement.
- [ ] Application lancée en administrateur : message d'échec explicite (UIPI).
- [ ] Mode d'observation « à la demande » : confirmation avant chaque tâche ; « continu » : point bleu permanent.

## 5. Voix
- [ ] Micro (Island ou Assistant) : l'Island passe en « Écoute » ; un 2ᵉ clic interrompt et relâche le micro (voyant Windows éteint).
- [ ] Première dictée : téléchargement du modèle Whisper, puis transcription en français ; l'instruction part automatiquement.
- [ ] Réponse vocale facultative (Paramètres › Voix) lue à la fin d'une tâche.
- [ ] Composants absents : message clair, bouton micro désactivé.

## 6. Données
- [ ] Historique : conversations et activités conservées après redémarrage ; suppression unitaire et totale ; rétention automatique.
- [ ] Captures conservées uniquement si l'option est activée ; supprimées avec l'historique.
