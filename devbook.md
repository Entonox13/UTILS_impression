# Devbook — Préparation d'impression

Notes de développement et journal. Le [README](README.md) décrit le produit. Ce fichier décrit comment le PDF est assemblé, et ce qui a été livré.

## Notes de dev

### Décisions figées

- Impression recto-verso uniquement. Une feuille physique = deux pages consécutives du PDF. Le recto est la page impaire, le verso la page paire.
- Interface graphique seule, en français. Pas de ligne de commande, pas d'envoi à l'imprimante.
- Le nombre de copies est propre à chaque tas. Une copie est le document entier, pages dans l'ordre d'origine, répétée telle quelle (ABC ABC, pas AA BB CC).
- Les copies d'un document de plusieurs pages se suivent sans page vide. Si ce document a un nombre impair de pages, la copie suivante commence au verso de la précédente.
- Un document d'une seule page est un recto. Chaque copie est suivie d'un verso blanc, au format de cette page, sauf après la toute dernière page du fichier produit.
- Modes feuille : une feuille de séparation devant chaque tas, y compris le premier. Mention centrée au recto, verso blanc. Mention vide ou composée d'espaces = feuille entièrement blanche. Le format de cette feuille est, selon le mode, l'A4 portrait, l'A3 portrait, ou la première page du PDF du tas. Les pages du document ne changent pas de taille.
- Mode rotation : pas de feuille de séparation. Tas 1, 3, 5… dans le sens d'origine. Tas 2, 4, 6… : 180° ajoutés à la rotation déjà portée par chaque page. Les champs de mention sont inactifs.
- Un tas suivant commence toujours sur un nouveau recto. Si le tas courant se termine sur un recto, une page blanche est ajoutée : c'est le verso de la dernière page de contenu, au même format que cette page. Rien n'est ajouté après le dernier tas.
- En mode « selon la première page », la feuille de séparation a le format visuel de la première page du PDF source. En A4 ou A3, les deux pages de la feuille ont la taille ISO portrait (210 × 297 mm, ou 297 × 420 mm).
- Le fichier produit ne remplace pas le PDF source.
- Au plus 99 tas. Chaque tas a au moins une copie.

### Assemblage

`output_page_count` et `build_pdf` appliquent la même règle. Pour chaque tas, dans l'ordre :

1. En mode feuille, ajouter deux pages (recto de mention, verso blanc), au format choisi par le mode.
2. Ajouter Y fois toutes les pages du document. En mode rotation, tourner ces pages de 180° lorsque le tas est pair (2, 4, 6…). Si le document n'a qu'une page, ajouter un verso blanc après chaque copie tant qu'une page suit dans le fichier.
3. Si le document a plusieurs pages, qu'un autre tas suit et que le nombre de pages écrites est impair, ajouter une page blanche.

Le départ se fait à zéro page, donc la première feuille commence sur un recto. Le remplissage de l'étape 3 ramène le compte à un nombre pair, et le tas suivant commence lui aussi sur un recto.

Exemple, document de 3 pages, tas « A » (1 copie) puis tas « B » (2 copies), mode feuille : 14 pages. Feuille A, trois pages de contenu et un verso de remplissage, feuille B, puis les deux copies qui s'enchaînent (la seconde commence au dos de la page 3 de la première).

### Fichiers

- `pdf_builder.py` assemble le PDF. Il ne connaît pas l'interface. PyMuPDF série 1 (`pymupdf>=1.24,<2`) copie les pages, règle la rotation et dessine la mention. La police est `fonts/DejaVuSans.ttf`, emportée dans l'exécutable ; les chemins système restent un secours. La série 2 du paquet installe en plus un moteur d'analyse de mise en page : elle n'est pas utilisée.
- `app.py` est la fenêtre tkinter. On y ajoute plusieurs PDF, et chaque tas choisit le sien. La génération tourne hors du fil de l'interface. Le résumé de pages appelle `output_page_count`.
- `tests/test_pdf_builder.py` vérifie l'ordre des pages, les feuilles, le remplissage, les formats et la rotation.
- `requirements.txt` fixe la série 1 de PyMuPDF. Tkinter vient du paquet système `python3-tk`.

## Journal de dev

### 2026-12-02 — Cadrage

Besoin lu dans le cahier des charges, puis précisé : fenêtre graphique, recto-verso, nombre de copies différent par tas, feuille entière nommée devant chaque tas, ou rotation de 180° un tas sur deux à partir du tas 2. Le résultat est un PDF enregistré, sans impression directe.

### 2026-12-03 — Assembleur

`pdf_builder.py` écrit le PDF selon les règles ci-dessus. Les erreurs visibles sont en français : fichier introuvable, PDF illisible, PDF chiffré, PDF sans page, copie manquante, destination identique au source.

PyMuPDF 1.28.2 est installé dans `.venv`. La version 2.2, tirée par un `pip install pymupdf` sans borne, ajoutait numpy et onnxruntime : la contrainte `<2` écarte ce lot.

### 2026-12-03 — Interface

`app.py` ouvre une fenêtre : fichier, mode, nombre de tas de 1 à 99, une ligne par tas (copies et mention), résumé, enregistrement. Augmenter le nombre de tas conserve les lignes déjà saisies. Le mode rotation désactive les mentions. Le nom proposé est `nom_original_impression.pdf`.

Vérifié à l'écran : la fenêtre s'affiche, deux tas avec 1 et 2 copies d'un document de 3 pages annoncent 14 pages en mode feuille, passer à trois tas conserve la mention du premier, et le mode rotation désactive les champs de nom (4 copies, 13 pages pour ce même exemple).

### 2026-12-03 — Tests et lancement

`python3 -m unittest tests/test_pdf_builder.py` : 15 tests, tous passés. Ils couvrent un document d'une page et un document de trois pages, l'ordre collationné, la mention avec accent, le verso blanc, le remplissage de fin de tas, le format de la feuille et du remplissage, l'absence de feuille en rotation, la rotation de 180° sur les seuls tas pairs, une rotation d'origine conservée (90° devient 270°), ainsi que le fichier absent, illisible, vide ou chiffré.

`python3-tk` et `python3-venv` ne sont pas installés sur la machine : l'installation système demande un mot de passe. Le contrôle de la fenêtre a utilisé les bibliothèques Tk extraites localement, sans les installer. Pour lancer l'application par le chemin du README, il reste à exécuter `sudo apt install python3-tk python3-venv`. Le `.venv` déjà présent contient PyMuPDF ; après l'installation de `python3-tk`, `.venv/bin/python app.py` suffit.

### 2026-12-03 — Copies par référence

Chaque copie est une nouvelle page, et cette page pointe vers les flux de contenu déjà copiés lors de la première insertion. Tourner un tas de 180° ne change que l'entrée `/Rotate` de la page. Trente copies d'une page d'environ 1 Mo donnent un fichier d'environ 1,1 Mo en mode rotation, et 1,5 Mo avec une feuille de séparation (la police du nom). Un test vérrouille ce partage : 20 copies, deux tas, un seul objet de contenu.

### 2026-12-03 — Build GitHub

`.github/workflows/build.yml` se lance à chaque push. Le job Windows produit `Preparation-impression.exe` (PyInstaller, un seul fichier, sans console). Le job Ubuntu produit `Preparation-impression-x86_64.AppImage` : PyInstaller en dossier, puis `packaging/build-appimage.sh`.

Sur la branche `main`, un troisième job publie ces deux fichiers dans la release « Version courante », tag `continu`, marquée comme dernière version. Les liens du README (`/releases/latest/download/...`) pointent donc toujours vers le dernier envoi sur `main`. Chaque nouvel envoi remplace les fichiers de cette release.

Ubuntu n'utilise pas le Python de `setup-python`, compilé sans Tcl/Tk. Il installe `python3-tk` et construit avec le Python du système. DejaVu Sans est dans `fonts/` pour que la mention fonctionne dans l'exe, où les chemins `/usr/share/fonts` n'existent pas.

### 2026-12-03 — Premier build GitHub

L'AppImage s'est construite (environ 38 Mo, artefact du run). L'exe Windows non : le test d'un PDF illisible laissait le fichier verrouillé, et la suppression du dossier temporaire échouait. `gc.collect()` après l'échec d'ouverture, et un nettoyage de test qui ignore ce verrou, corrigent ça. La publication n'a pas eu lieu, elle attend les deux fichiers.

### 2026-12-03 — Plusieurs PDF

Chaque tas porte son fichier et son nombre de pages. `build_pdf` ouvre chaque chemin une seule fois, donc les copies d'un même PDF restent des références. La feuille de séparation prend le format de la première page de ce fichier. La fenêtre a une liste de documents et, sur chaque ligne de tas, une liste déroulante. Vingt tests passent, dont deux fichiers de longueurs différentes et deux contenus distincts. La fenêtre a été ouverte : sans PDF le résumé le dit, deux tas (3 pages puis 1 page en deux exemplaires) annoncent 10 pages, retirer un fichier ramène les tas au premier restant.

### 2026-12-03 — Document d'un seul recto

Deux copies d'un PDF d'une page tombaient au recto et au verso de la même feuille. Chaque copie d'un document d'une page est maintenant suivie d'un verso blanc, sauf après la dernière page du fichier. Le décompte et l'assemblage suivent la même règle. Deux tests couvrent trois copies avec feuille de séparation, et deux copies en rotation sans page blanche finale.

### 2026-12-03 — Feuilles de séparation A4 et A3

Quatre modes : séparation A4, séparation A3, séparation au format de la première page, retournement 180°. Seules les deux pages de la feuille de séparation prennent le format forcé. Le décompte de pages est le même pour les trois modes à feuille. Les mentions restent saisissables dans ces trois modes.
