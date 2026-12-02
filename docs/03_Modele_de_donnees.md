# 03 — Modèle de données (projet)

La page 1 produit et relit **exactement** cette structure (`dict` Python, enregistrée en JSON). Exemples complets : `examples/demo_site_A.json`, `examples/demo_site_B.json`.

## Racine

```json
{ "version": 2, "version_config": "2.1", "derniere_generation": { … }, "systeme": { … }, "radios": [ … ] }
```

| Clé | Type | Obligatoire | Défaut | Règle |
|---|---|---|---|---|
| `version` | entier | oui | `2` (`M.FORMAT_PROJET`) | Version du **format** de fichier. Ne pas confondre avec `version_config`. Un fichier au format 1 est converti à l'ouverture par `M.normaliser_projet` (voir « Entrées en tension ») |
| `version_config` | texte `X.Y` | non | `"1.0"` | Version de la **configuration**. Calculée par le moteur, jamais saisie (voir ci-dessous) |
| `derniere_generation` | objet | non | absent | Copie de `systeme` + `radios` au moment de la dernière génération. Écrite par `M.preparer_generation`, ne pas modifier |

### Version de configuration

À chaque clic sur **Générer la configuration**, l'interface appelle `projet, niveau = M.preparer_generation(projet)` **avant** `M.calculer_plan(projet)`. Le moteur compare le projet à `derniere_generation` :

| Modification depuis la dernière génération | Niveau | Exemple |
|---|---|---|
| Radio ajoutée, supprimée ou déplacée dans la liste | majeure | 2.3 → **3.0** |
| Périphérique ajouté, supprimé ou remplacé par un autre type | majeure | 2.3 → **3.0** |
| Surveillance MAINV activée ou désactivée | majeure | 2.3 → **3.0** |
| Un registre existant de la base disparaît ou désigne un autre équipement (ex. entrée d'un câble déplacée sur une remote ; deux câbles qui échangent leurs entrées) | majeure | 2.3 → **3.0** |
| Tout autre changement : sortie d'un périphérique, entrée qui ne décale aucun registre, sortie ajoutée à un feu, entrée MAINV, IP, puissance, rôle, amont, renommage, inversion, textes, clé… | mineure | 2.3 → **2.4** |
| Aucun changement | — | 2.3 reste 2.3 |

- Première génération d'un projet (pas de `derniere_generation`) : la version reste `version_config` (1.0 par défaut).
- Un renommage de radio est mineur : une radio est considérée comme renommée si son ancien nom a disparu et qu'elle occupe la même position.
- Tous les fichiers générés portent la version dans leur nom : préfixe `M.base_nom_fichier(plan)` = `<nom_projet>_V<version>`.

## `systeme`

| Clé | Type | Obligatoire | Défaut | Règle de saisie |
|---|---|---|---|---|
| `nom_projet` | texte | oui | `""` | Nom du projet CConfig (nom du fichier .cdb) |
| `system_name` | texte | oui | `""` | 1 à 32 caractères `A-Z a-z 0-9 _ -` |
| `cle_chiffrement` | texte | oui | généré | 8 à 63 caractères ASCII visibles, sans espace. Bouton « Générer » → `M.generer_cle()` |
| `puissance_dbm` | entier | oui | `34` | 10 à 40 |
| `proprietaire` | texte | non | `""` | libre |
| `contact` | texte | non | `""` | libre |
| `description` | texte | non | `""` | libre |
| `localisation` | texte | non | `""` | libre |
| `ioplus_actif` | booléen | non | `false` | IO Plus livré activé dans les `.sconf` et les XML des radios. `false` et absent sont équivalents : les projets existants ne changent pas (pas de nouvelle version). Passer de `false` à `true` (ou l'inverse) est une modification **mineure** |
| `redemarrage_auto` | booléen | non | `false` | Redémarrage automatique des radios (Fail Safe Reboot). `false` et absent sont équivalents. Changer l'option est une modification **mineure**. |

### XML des radios (moteur v2.1)

Un fichier par radio (`<nom_projet>_V<version>_<radio>.xml`), au format E2Config de l'export « configuration » de la page web de la radio : réseau, E/S, mappings, fail-safe, tableau de bord, IO Plus et, **sur la base seulement**, la liste du datalog (liste standard, plus `ANA` / `ANA_FAIL` / `AO` si le site a des E/S analogiques). Le groupe IO Plus est toujours présent (vide et désactivé sur une radio sans logique, pour effacer une ancienne logique). Les réglages Scan Rate (30) et Records per File (2880) du datalog ne font pas partie du XML : ils se règlent à la main sur la base.

## `radios` (liste ordonnée)

L'ordre de la liste **compte** : la première radio est obligatoirement la base, l'ordre fixe la numérotation des registres. 17 radios maximum.

| Clé | Type | Obligatoire | Défaut | Règle de saisie |
|---|---|---|---|---|
| `nom` | texte | oui | — | 1 à 20 caractères `A-Z a-z 0-9 _ -`, unique |
| `role` | `"base"` / `"repeater"` / `"remote"` | oui | `"remote"` | une seule base, en première position |
| `amont` | texte | si remote/repeater | — | nom d'une radio de rôle base ou repeater (liste déroulante) |
| `ip_octet` | entier | oui | voir ci-dessous | 100 à 254, unique. IP = 192.168.1.`ip_octet` |
| `puissance_dbm` | entier ou `null` | non | `null` | `null` = puissance générale ; sinon 10 à 40 |
| `titre_page` | texte | non | `""` | titre du tableau de bord web ; vide = nom de la radio |
| `description` | texte | non | `""` | vide = description générale |
| `inversion_entrees` | booléen | non | `false` | inverse toutes les détections (DI) de la radio |
| `inversion_sorties` | booléen | non | `false` | inverse toutes les sorties (DO) de la radio |
| `mainv` | objet | oui | `{"actif": true, "di": 8}` | présence secteur : `{"actif": false}` ou `{"actif": true, "di": 1..8}` |
| `batterie_ai` | entier | non | absente | `1` = AI1 0-20 V (30009), `2` = AI2 0-20 V (30010). **Absente** = borne BAT (30007). L'interface supprime la clé quand « Borne BAT de la radio » est choisi ; le moteur accepte aussi `null`. AI3/AI4 refusées (0-5 V). Changer l'option = modification mineure |
| `peripheriques` | liste | oui | `[]` | voir ci-dessous |

`ip_octet` par défaut pour une nouvelle radio : `100` pour la base, sinon le plus petit nombre ≥ 101 non utilisé.

## `peripheriques`

Chaque élément a un `type`, un `nom` (1 à 15 caractères `A-Z a-z 0-9 _`, unique dans la radio) et des champs propres au type :

| `type` | Libellé à afficher | Champs | Exemple |
|---|---|---|---|
| `CABLE` | Câble (détection) | `di`: liste de 1 entier | `{"type":"CABLE","nom":"CABLE1","di":[1]}` |
| `LIDAR3` | Lidar 3 sorties | `di`: liste de 3 entiers | `{"type":"LIDAR3","nom":"LIDAR","di":[3,4,5]}` |
| `LIDAR6` | Lidar 6 sorties | `di`: liste de 6 entiers | `{"type":"LIDAR6","nom":"LIDAR","di":[1,2,3,4,5,6]}` |
| `ALARME_BT` | Alarme bouton/BT | `di`: liste de 1 entier | `{"type":"ALARME_BT","nom":"BT_ALARME","di":[1]}` |
| `ENTREE` | Entrée générique | `di`: liste de 1 entier | |
| `RADAR` | Radar (4-20 mA) | `ai`: 1 à 4 ; `seuil_haut_ma` ; `hysteresis_ma` (déf. 0.8) ; `variation_ma` (déf. 0.8) ; `tmin_s` (déf. 10) ; **échelle facultative** : `mesure_4ma` et `mesure_20ma` (valeur mesurée à 4 et à 20 mA, ex. 0 et 1000), `unite` (déf. `cm`, 8 caractères max) | `{"type":"RADAR","nom":"RADAR1","ai":1,"seuil_haut_ma":12.0,"hysteresis_ma":0.8,"variation_ma":0.8,"tmin_s":10}` |
| `FEU` | Feu | `do_rouge` (obligatoire), `do_orange_cli` (orange clignotant), `do_orange_fixe` (orange fixe), `do_vert` : entier ou `null`. Au moins un des deux oranges | `{"type":"FEU","nom":"F1","do_rouge":1,"do_orange_cli":2,"do_orange_fixe":3,"do_vert":4}` |
| `SIRENE` | Sirène | `do` | `{"type":"SIRENE","nom":"SIRENE","do":3}` |
| `FLASH` | Flash | `do` | |
| `SIRENE_FLASH` | Sirène + flash (1 sortie) | `do` | |
| `CAMERA` | Caméra | `do` | |
| `SPOT` | Spot | `do` | |
| `CAMERA_SPOT` | Caméra + spot (1 commande) | `do_camera`, `do_spot` | `{"type":"CAMERA_SPOT","nom":"CAM","do_camera":1,"do_spot":2}` |
| `SORTIE` | Sortie générique | `do` | |
| `ENTREE_ANA` | Entrée analogique (mesure) | `ai` : 1 à 4 ; `mode` : `courant` (0-20 mA) ou `tension` (**AI1/AI2 0-20 V, AI3/AI4 0-5 V**) ; échelle facultative, pour l'affichage seulement : `mesure_bas`, `mesure_haut` (valeur à 4 mA et à 20 mA en courant ; à 0 V et à 20 V sur AI1/AI2, à 0 V et à 5 V sur AI3/AI4 en tension), `unite` (1 à 8 caractères) ; réglages avancés facultatifs `etalonnage` et `alarme_radio` (voir plus bas) | `{"type":"ENTREE_ANA","nom":"BATT_CAM","ai":2,"mode":"tension","mesure_bas":0,"mesure_haut":20,"unite":"V"}` |
| `SORTIE_ANA` | Sortie analogique 4-20 mA | `ao` : 1 ou 2 ; échelle facultative `mesure_bas`, `mesure_haut` (valeur à 4 et à 20 mA), `unite` | `{"type":"SORTIE_ANA","nom":"VANNE","ao":1}` |

**Ancien format du feu** (`do_orange`, avant la v1.5 du moteur) : `M.normaliser_projet(projet)` le convertit en `do_orange_cli` (l'ancien orange était un orange clignotant) et ajoute `do_orange_fixe: null`. `M.valider`, `M.calculer_plan` et `M.preparer_generation` appliquent cette conversion d'eux-mêmes ; l'interface l'appelle à l'ouverture pour que le fichier enregistré soit au nouveau format.

**Registres de commande** (base) : rouge 401–410, orange clignotant 411–420, orange fixe 421–430, autres signalisations 431–440, **vert 441–450** (n = numéro du feu sur le site). Les sites existants gardent ainsi leurs adresses ; le vert est simplement ajouté à la fin. Fail-safe des commandes : 401 × 50.

**Liste des registres** (`plan['registres']`, page 2, PDF, Excel, noms dans le `.cdb`) : elle ne contient **pas** les registres d'échec (152xx–157xx, 15501). Ces registres restent utilisés par les mappings et l'IO Plus, mais n'ont pas d'intérêt pour l'exploitation.

**Échelle du radar** : si `mesure_4ma` et `mesure_20ma` sont renseignés, les tableaux de bord affichent le radar dans `unite` (conversion linéaire), et la description du registre 352nn donne la correspondance (`16384 = 4 mA = 0 cm, 49152 = 20 mA = 1000 cm`). Le registre contient toujours la valeur brute 4–20 mA (16384–49152) : une radio ne stocke que des entiers. Les seuils restent enregistrés en mA ; `M.ma_vers_unite(ma, p)` et `M.unite_vers_ma(v, p)` servent à les afficher et à les saisir dans l'unité.

**Tableau de bord de la base** (50 éléments au maximum, limite ELPRO) : toutes les alarmes (détections) et tous les radars ; **une seule commande de chaque genre** (feu rouge, orange clignotant, orange fixe, vert, sirène, flash, caméra…, la première du site) ; tous les BATTV, MAINV, RSSI et comflags. S'il y a plus de 50 éléments, les RSSI sont retirés et `plan['avertissements']` contient un message.

**Entrées et sorties analogiques génériques (moteur v2.0)** : mesure seule, **sans alarme** (les alarmes éventuelles sont faites par le datalogger). Registres de la base : mesures **35301–35350** (valeur brute : 16384 = 4 mA, 49152 = 20 mA en courant ; en tension 8192 = 0 V, 49152 = 20 V sur AI1/AI2, 49152 = 5 V sur AI3/AI4), consignes **45001–45020** (écrites par la supervision, recopiées vers l'AO de la radio : 16384 = 4 mA, 49152 = 20 mA), échec de lecture **158xx** (non listé, comme les autres registres d'échec). Numérotation dans l'ordre des radios puis des AI/AO. Au plus 50 entrées et 20 sorties analogiques sur le site. Une AI sert soit à un radar, soit à une entrée analogique.

**Entrées en tension (moteur v2.4, d'après le manuel 415U-2)** : AI1 et AI2 mesurent 0-20 mA ou 0-20 V (détection automatique), AI3 et AI4 0-20 mA ou 0-5 V (interrupteurs DIP).

| | Courant | Tension |
|---|---|---|
| AI1 / AI2 | 30001 / 30002 (Ain1/Ain2), Span 2048 | **30009 / 30010 (Ain5/Ain6), 0-20 V, Span 2048 toujours** |
| AI3 / AI4 | 30003 / 30004 (Ain3/Ain4), Span 2048 | **30011 / 30012 (Ain7/Ain8), 0-5 V, Span 8192** |

Sur toutes les radios, les E/S en tension sont écrites avec des réglages fixes (`.cdb` et XML) : Ain5 « AI1 (0-20V) » et Ain6 « AI2 (0-20V) » Zero 8192 / Span 2048 ; Ain7 « AI3 (0-5V) » et Ain8 « AI4 (0-5V) » Zero 8192 / Span 8192. AI1 et AI2 ont toujours Span 2048, en courant comme en tension, pour que la campbell lise toutes les mesures de la même façon.

**Conversion des fichiers au format 1** : la 1.6.0 plaçait « AI3/AI4 en tension » sur 30009/30010, c'est-à-dire en réalité AI1/AI2. À l'ouverture, `M.normaliser_projet` convertit une entrée en tension AI3 → AI1, AI4 → AI2 (le registre qu'elle utilisait réellement), retire son étalonnage et passe `version` à 2. L'interface affiche un message pour chaque entrée convertie. Le plan de registres ne change pas ; la génération suivante est une version **mineure** (les fichiers des radios changent : Span 2048).

**Réglages avancés d'une entrée analogique (moteur v2.3)** : deux clés facultatives, les mêmes réglages que dans CConfig. **`etalonnage` seulement sur AI3/AI4** (AI1/AI2 : Span toujours 2048, message de `M.valider()`) ; `alarme_radio` sur toutes les entrées. Clé absente = réglage standard (fichiers identiques à la v2.2).

| Clé | Contenu | Effet |
|---|---|---|
| `etalonnage` | `{"reg_bas": 8192, "reg_haut": 30720, "eng_bas": 0, "eng_haut": 25}` : registres entiers 0–65535, `reg_bas < reg_haut`, `eng_bas ≠ eng_haut` | Écrit Zero, Span, RegLow, RegHigh, EngLow, EngHigh de l'E/S de la radio (`Span = (reg_haut − reg_bas) / (eng_haut − eng_bas)`, calculé par `M.reglages_ai`). Donne aussi l'échelle du registre 353nn (tableau de bord, description) : **ne se cumule pas** avec `mesure_bas` / `mesure_haut`. `unite` par défaut `V` |
| `alarme_radio` | `{"bas": 11.4, "haut": 14.6, "fenetre": 0}` : `bas ≤ haut`, `fenetre` 0 ou 1 | Écrit SPLow, SPHigh, SPWindow de l'E/S ; repris comme alarmes basse / haute du tag du tableau de bord |

Le nom de l'entrée dans la radio (IO et nom des registres 30009–30012 en tension) est celui du périphérique. Modifier ces réglages est une modification **mineure** (aucun registre ne bouge). Exemple : batterie d'une caméra sur l'AI4 de la base, 0–25 V sur 8192–30720, alarmes 11,4 / 14,6 V.

**Noms** : les noms de registres et de tags du tableau de bord sont limités à 15 caractères (`M.NOM_MAX`) et uniques, construits par `M.nom_court(station, libellé)`. Au-delà, la radio affiche un nom d'E/S par défaut à la place (constaté sur radio : un tag de 16 caractères est remplacé par DIn1, DOut5…).

Plages : `di` et `do` de 1 à 8 ; `ai` de 1 à 4 ; `ao` 1 ou 2 ; une même DI/DO/AI/AO ne peut servir qu'une fois dans la radio (MAINV compris).

Contraintes vérifiées par `M.valider()` (rien à coder côté interface, seulement afficher les messages) :
- radars d'une même radio sur des AI consécutives. La base accepte tous les périphériques ; un radar sur la base est simplement recopié en local dans son registre 352nn (pas d'IO Plus) ;
- au plus 10 feux et 10 signalisations autres sur tout le site ;
- seuil radar entre 4 et 20 mA ; hystérésis entre 0,1 et (seuil − 4) ; variation 0,1 à 8 mA ; tmin 1 à 3600 s ;
- pas de boucle dans les amonts.

## Champ ignoré

Toute autre clé est ignorée par le moteur. Ne pas en ajouter.
