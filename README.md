**Attention : ce programme est encore en test.** Il n'est pas fini. Le PDF généré peut encore changer. Contrôlez toujours le résultat avant d'imprimer une grande série.

# Préparation d'impression

Ce programme prépare l'impression de plusieurs documents, rangés en piles. Vous ajoutez les PDF de la journée, puis, pour chaque pile, vous choisissez le fichier, le nombre d'exemplaires et éventuellement un nom. Il enregistre un nouveau PDF, prêt à être imprimé en recto-verso. Il n'envoie rien à l'imprimante.

## Télécharger

Aucun des deux fichiers ne s'installe. On le télécharge, puis on le lance.

- [Télécharger pour Windows](https://github.com/Entonox13/UTILS_impression/releases/latest/download/Preparation-impression.exe) : un seul fichier, `Preparation-impression.exe`
- [Télécharger pour Linux](https://github.com/Entonox13/UTILS_impression/releases/latest/download/Preparation-impression-x86_64.AppImage) : un seul fichier, `Preparation-impression-x86_64.AppImage`

Les deux liens pointent vers la [version courante](https://github.com/Entonox13/UTILS_impression/releases/latest), remplacée à chaque envoi sur la branche `main`. Le premier envoi met quelques minutes à construire les fichiers : les liens répondent une fois cette construction terminée.

Sous Windows, le premier lancement est un peu plus long. Windows peut aussi afficher un avertissement, parce que le fichier n'est pas signé. Choisir **Informations complémentaires**, puis **Exécuter quand même**.

Sous Linux, rendre le fichier exécutable (clic droit, Propriétés, autoriser l'exécution), puis double-cliquer. En ligne de commande :

```bash
chmod +x Preparation-impression-x86_64.AppImage
./Preparation-impression-x86_64.AppImage
```

## Notice

### Ce que vous préparez

Une **pile** est un groupe d'exemplaires que vous voulez retrouver ensemble à la sortie de l'imprimante. Chaque pile a son document et son nombre d'exemplaires. Le même PDF peut servir à plusieurs piles. Un exemplaire, c'est le document choisi, de la première page à la dernière, répété autant de fois que demandé.

Le PDF produit est fait pour une impression **recto-verso**. Une feuille de papier correspond à deux pages du fichier : le recto, puis le verso. Au moment d'imprimer, choisissez **recto-verso** sur l'imprimante. En recto seul, les feuilles de séparation et l'enchaînement des pages ne tombent plus juste. La fenêtre le rappelle.

### La fenêtre

1. **Ajouter des PDF…** pour les documents de la journée. Chaque fichier affiche son nombre de pages. **Retirer** enlève le document sélectionné.
2. Choisir le mode de séparation : **Séparation A4**, **Séparation A3**, **Selon la première page**, ou **Retournement 180°**.
3. Indiquer le **nombre de piles**. Une ligne apparaît pour chacune.
4. Sur chaque ligne, choisir le **fichier**, puis le **nombre d'exemplaires**. Hors retournement, la **mention** est le nom imprimé sur la feuille qui précède cette pile. Une mention vide laisse cette feuille blanche.
5. Le résumé annonce combien de pages aura le fichier.
6. **Générer le PDF…** propose d'enregistrer le résultat. Avec un seul document, le nom proposé est `nom_original_impression.pdf`. Avec plusieurs documents, c'est `impression.pdf`. **Quitter** ferme la fenêtre.

### Séparer les piles par une feuille

Une feuille entière est placée devant chaque pile, y compris la première. Le nom de la pile est au recto, le verso reste blanc. Cette feuille sert à retrouver la pile dans le tas de papier.

Trois formats sont proposés. **Séparation A4** et **Séparation A3** forcent cette feuille en A4 ou en A3 portrait, quel que soit le document. Une feuille plus grande ou plus petite que les copies se repère au tri. **Selon la première page** lui donne le format de la première page du PDF de la pile. Les pages des documents gardent toujours leur taille d'origine.

Les exemplaires d'une même pile se suivent sans feuille blanche entre eux. Si le document a un nombre impair de pages, l'exemplaire suivant commence au verso du précédent.

Un document d'une seule page est un recto. Chaque exemplaire a alors son verso blanc, et ce qui suit commence sur une feuille neuve. S'il y a une pile après, ce verso blanc est là : la feuille de séparation de la pile suivante ne se retrouve pas au dos de l'exemplaire. Seule la dernière page de tout le fichier n'a rien derrière elle. L'imprimante laisse ce dernier verso vide.

La pile suivante commence toujours sur une feuille neuve.

Exemple. Le sujet du cours (3 pages), une pile « Accueil » d'un exemplaire, puis les exercices (un autre PDF), une pile « Atelier » de deux exemplaires :

- une feuille marquée Accueil
- l'exemplaire Accueil
- une feuille marquée Atelier
- les deux exemplaires Atelier, à la suite

### Séparer les piles en les tournant

Il n'y a pas de feuille intercalaire. La première pile est dans le sens du document, la deuxième est tournée de 180°, la troisième reprend le sens du document, et ainsi de suite. En prenant la liasse, on voit où une pile s'arrête parce que le texte change de sens. Les champs de mention ne servent pas dans ce mode.

Là aussi, une nouvelle pile commence sur une feuille neuve.

## Pour modifier le programme

Le reste de cette page concerne le code. La notice ci-dessus suffit pour utiliser l'outil.

Prérequis : Python 3, les paquets `python3-tk` et `python3-venv`, et PyMuPDF série 1.

```bash
sudo apt install python3-tk python3-venv
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 app.py
```

Tests : `python3 -m unittest tests/test_pdf_builder.py`.

La construction automatique est décrite dans [devbook.md](devbook.md). Le suivi des constructions est sur la page [Actions](https://github.com/Entonox13/UTILS_impression/actions/workflows/build.yml). Le besoin d'origine est dans [cahier des charges.txt](cahier%20des%20charges.txt).
