# Historique des versions

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Numérotation [SemVer](https://semver.org/lang/fr/).

## [1.9.0] — 2026-12-02

### Ajouté
- Tension batterie lue sur une entrée analogique (option par radio « Tension batterie ») : borne BAT de la radio (30007, comme avant), AI1 0-20 V (30009) ou AI2 0-20 V (30010). Pour une radio alimentée par un convertisseur, la batterie câblée sur AI1 ou AI2 est lue directement. La valeur brute est recopiée dans 305xx de la base : la campbell la convertit par (brut − 8192) / 2048 V. AI3/AI4 sont refusées (0-5 V). Les fichiers sans l'option ne changent pas. Moteur v2.6.

## [1.8.0] — 2026-11-17

### Ajouté
- Redémarrage automatique des radios (option du site, désactivée par défaut) : chaque remote vérifie toutes les 10 minutes sa liaison avec la base et redémarre seule après 4 h sans liaison (Fail Safe Reboot) ; la base aussi si toutes les remotes sont muettes (IO Plus activé). Au redémarrage, la remote fait renvoyer ses commandes par la base. Le réglage Fail Safe Reboot est dans le XML de chaque radio ; avec le .cdb, il se règle à la main. Moteur v2.5.

## [1.7.0] — 2026-11-09

### Ajouté
- Mise à jour automatique : ELPRO Config vérifie une fois par jour si une nouvelle version est publiée et l'installe en un clic (À propos › Rechercher les mises à jour…). L'installateur téléchargé est contrôlé par son empreinte SHA-256. Fonctionne à partir de la version suivante : la 1.7.0 s'installe encore à la main.

## [1.6.1] — 2026-11-02

### Corrigé
- Entrées analogiques en tension, d'après le manuel 415U-2 : **AI1/AI2 0-20 V** sur les registres 30009/30010 (Ain5/Ain6), toujours Zero 8192 / **Span 2048** ; **AI3/AI4 0-5 V** sur 30011/30012 (Ain7/Ain8), Span 8192. La 1.6.0 plaçait « AI3/AI4 en tension » sur 30009/30010, c'est-à-dire en réalité AI1/AI2. Les E/S en tension sont écrites avec ces réglages fixes sur toutes les radios (`.cdb` et XML). Le mode Tension propose AI1 à AI4 ; l'étalonnage n'est possible que sur AI3/AI4.
- Conversion automatique des anciens fichiers (format 1 → 2) : une entrée en tension AI3/AI4 devient AI1/AI2 (le registre qu'elle utilisait), sans étalonnage, avec un message à l'ouverture. Les registres ne changent pas ; la génération suivante est une version mineure.

## [1.6.0] — 2026-10-27

### Ajouté
- Entrée analogique : groupe repliable **« Réglages avancés de la radio »** avec l'**étalonnage** de l'entrée (registre bas / haut ↔ valeur basse / haute, d'où Zero et Span de la radio, « Span calculé » affiché) et les **seuils d'alarme de la radio** (seuil bas, seuil haut, fenêtre), écrits dans le `.cdb` et le XML. L'étalonnage donne aussi l'échelle du registre 353nn ; les seuils sont repris comme alarmes du tableau de bord. Sans ces réglages, les fichiers générés ne changent pas.

## [1.5.0] — 2026-10-26

### Ajouté
- Périphérique **Entrée analogique** (mesure seule, sans alarme) : mode courant 0-20 mA (AI1–AI4) ou tension 0-5 V (AI3–AI4), échelle facultative (valeur basse, valeur haute, unité). Mesures dans les registres 35301–35350 de la base, affichées dans le tableau de bord (groupe « Mesures ») dans l'unité de l'échelle.
- Périphérique **Sortie analogique 4-20 mA** : AO1–AO2, échelle facultative. Consignes dans les registres 45001–45020 de la base (écrites par la supervision, recopiées vers l'AO de la radio), groupe « Consignes AO » du tableau de bord.
- Câblage (page 2, PDF, Excel) et checklist de mise en service : lignes des entrées et sorties analogiques.
- **XML de chaque radio** (bouton « Générer les XML des radios ») : configuration complète au format de l'export de la page web de la radio (réseau, E/S, mappings, fail-safe, tableau de bord, IO Plus et, sur la base, liste du datalog), à charger sans CConfig. Scan Rate et Records per File du datalog restent à régler à la main sur la base.
- Option **« IO Plus activé dans les fichiers générés »** (page 1, avec confirmation) : IO Plus livré activé ou désactivé (défaut) dans les `.sconf` (`_ACTIVE` / `_DESACTIVE`) et les XML ; « IO Plus : activé » affiché en page 2.

### Corrigé
- Noms du tableau de bord limités à **15 caractères** (au lieu de 16) : les noms de 16 caractères étaient remplacés par `DIn1`, `DOut5`… sur la radio. Seuls certains noms sont raccourcis d'un caractère (ex. `B-BASE_F1_OR_CLI` → `B-BAS_F1_OR_CLI`) ; aucun numéro de registre ne change. Le nom d'un périphérique est limité à 15 caractères.

## [1.4.0] — 2026-10-19

### Modifié
- Version de configuration : une modification est désormais **majeure** dès qu'un registre existant de la base disparaît ou désigne un autre équipement (ex. entrée d'un câble déplacée sur une remote, ce qui décale les registres de détection 150nn ; deux câbles qui échangent leurs entrées). Renommer, changer une sortie ou ajouter une sortie à un feu restent des modifications mineures.

### Corrigé
- Un `\` dans un texte (description, propriétaire, clé de chiffrement…) faisait échouer l'export `.cdb` ou modifiait le texte écrit dans la radio. Le texte est maintenant écrit tel quel.
- Au-delà de 100 registres de détection, les détections chevauchaient les comflags 151xx sans avertissement. « Générer » refuse désormais le projet avec un message (sur une remote, les entrées libres entre la première et la dernière entrée utilisée comptent aussi).
- Le compte rendu PDF échouait quand un texte contenait `<…>` (ex. nom de projet `Site <A>`). Tout le texte est maintenant affiché tel quel.

## [1.3.0] — 2026-10-09

### Ajouté
- Radar : échelle facultative (mesure à 4 mA, mesure à 20 mA, unité ; 0–1000 cm par défaut). Les seuils se saisissent dans l'unité et le tableau de bord affiche le radar en cm ; le registre garde la valeur brute 4–20 mA.
- Remarques du moteur après génération : boîte « Configuration générée avec des remarques » (la génération reste valide).

### Modifié
- Tableau de bord de la base : toutes les alarmes et tous les radars, une seule commande de chaque genre (1 feu rouge, 1 orange clignotant, 1 orange fixe, 1 vert, 1 sirène…), tous les BATTV, MAINV, RSSI et comflags. Limite ELPRO de 50 éléments : au-delà, les RSSI sont retirés du tableau de bord (registres 351xx toujours disponibles) et une remarque est affichée.

### Corrigé
- Tableau de bord : les noms de registres et de tags font 16 caractères au plus et sont uniques. Les noms plus longs étaient remplacés sur la radio par `DIn1`, `DOut5`… Libellés de feu raccourcis : `ORANGE_CLI` → `OR_CLI`, `ORANGE_FIXE` → `OR_FIXE`.

## [1.2.0] — 2026-10-09

### Modifié
- Numérotation des commandes : autres signalisations en 431–440 (comme avant la 1.1.0), feu vert déplacé en 441–450. Les sites existants gardent leurs adresses.
- Les registres d'échec (152xx–157xx, 15501) ne figurent plus dans la liste des registres (page 2, PDF, Excel). Ils restent utilisés par les radios.

## [1.1.0] — 2026-10-09

### Ajouté
- Version de configuration incrémentée à chaque génération, version dans le nom de tous les fichiers générés.
- Feu à 4 sorties (rouge, orange clignotant, orange fixe, vert).
- Tous les périphériques sur la base, radar compris.

### Modifié
- Numérotation des commandes — vert 431–440, autres signalisations 441–450.
- Accents retirés des noms de fichiers.

## [1.0.1] — 2026-10-07

### Modifié
- Passage sous licence propriétaire Geoazimut SàRL ; mentions de copyright dans l'application et l'installateur.

### Ajouté
- Mentions de copyright Geoazimut SàRL : fenêtre « À propos », barre d'état, propriétés de l'exécutable, installateur (page « Contrat de licence »), compte rendu PDF et fichier Excel.

## 1.0.0 — 2026-10-06

Première version publique (retirée, remplacée par la 1.0.1).

### Ajouté
- Saisie d'un projet radio ELPRO 415U-2-C4 : système, radios (base, remotes, repeaters), amonts, IP, périphériques.
- Calcul automatique du plan de registres standard GeoAzimut, du polling et du fail-safe.
- Logique IO Plus de la base (comflags) et des remotes équipées d'un radar, livrée désactivée.
- Visualisation de la configuration générée, présentée comme dans CConfig.
- Exports : `.cdb` (CConfig), `.sconf` (IO Plus), compte rendu PDF, liste d'adresses Excel.
- Import d'un `.cdb` existant.
- Deux projets de démonstration fictifs (`demo_site_A`, `demo_site_B`).
- Installateur Windows pour tous les utilisateurs, avec icône sur le bureau et raccourci dans le menu Démarrer (au choix).

[1.5.0]: https://github.com/lucapancottigz/elpro-config/releases/tag/v1.5.0
[1.4.0]: https://github.com/lucapancottigz/elpro-config/releases/tag/v1.4.0
[1.3.0]: https://github.com/lucapancottigz/elpro-config/releases/tag/v1.3.0
[1.2.0]: https://github.com/lucapancottigz/elpro-config/releases/tag/v1.2.0
[1.1.0]: https://github.com/lucapancottigz/elpro-config/releases/tag/v1.1.0
[1.0.1]: https://github.com/lucapancottigz/elpro-config/releases/tag/v1.0.1
