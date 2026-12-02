# 02 — Page 1 : Configuration du système

Onglet « 1. Configuration ». Il remplit le projet décrit dans `03_Modele_de_donnees.md`.

## Barre d'outils (en haut de la fenêtre, visible sur les 2 pages)

| Bouton | Action |
|---|---|
| **Nouveau** | Demande confirmation si des modifications ne sont pas enregistrées, puis charge un projet vide : système par défaut, une seule radio `CA` de rôle base (`ip_octet` 100, MAINV DI8 actif), clé générée par `M.generer_cle()`. |
| **Ouvrir…** | Filtre `Projet ELPRO (*.elpro.json)`. Charge le JSON, appelle `M.normaliser_projet(projet)` (met à jour les fichiers d'un ancien format, ex. feu à 3 sorties), puis remplit les formulaires. Si la normalisation a changé quelque chose, le projet est marqué « non enregistré » (`*`). |
| **Enregistrer** / **Enregistrer sous…** | Écrit le projet en JSON (`ensure_ascii=False, indent=2`). Le fichier se termine **toujours** par `.elpro.json` : après la boîte de dialogue, si le chemin finit par `.json` sans `.elpro.json`, remplacer `.json` par `.elpro.json` ; s'il n'a pas d'extension, ajouter `.elpro.json`. Nom proposé : `M.nom_fichier(nom_projet) + '.elpro.json'`. |
| **Importer un .cdb…** | Filtre `CConfig (*.cdb)`. Appelle `M.importer_cdb(chemin)`. Si `M.ProjetProtege` est levée : message « Projet protégé par mot de passe : dans CConfig, enregistrer une copie sans protection ». Sinon, charger le projet retourné et afficher la liste des avertissements dans une boîte d'information. |

Le titre de la fenêtre affiche `ELPRO Config — <nom du fichier>` avec `*` si non enregistré.

## Disposition de la page

```
┌───────────────────────────── Système ─────────────────────────────┐
│ Nom du projet [_____________]   System Name [____________]          │
│ Version de configuration [V2.1]  À jour (…)                         │
│ Clé de chiffrement [________________________] [Générer] [👁]        │
│ Puissance générale [34 ▲▼] dBm                                      │
│ Propriétaire [______] Contact [______] Localisation [______]        │
│ Description [_______________________________________________]       │
├──────────────── Radios ─────────────────┬──── Radio sélectionnée ───┤
│ #  Nom      Rôle     IP    Amont  Pér.  │ (formulaire de la radio)  │
│ 1  CA       Base     .100   —      3    │                           │
│ 2  SM1      Remote   .101   CA     2    │ ── Périphériques ──       │
│ …                                       │ Type  Nom  Câblage  [✎][✕]│
│ [+ Ajouter] [Supprimer] [▲] [▼]          │ [+ Ajouter un périph.]    │
└─────────────────────────────────────────┴───────────────────────────┘
                                             [  Générer la configuration  ]
```

### Bloc « Système »

Un champ par clé de `systeme`, plus la ligne **Version de configuration** : champ en lecture seule `V<M.version_config(projet)>` (jamais saisi : calculé à la génération) et libellé d'état calculé avec `M.classer_modification(projet['derniere_generation'], projet)` (« Jamais générée », « À jour », « Modification mineure/majeure — prochaine génération : V… »). Détail : `COMPLEMENT_V1.5.md`, étape 2. La clé est masquée par défaut (bouton œil pour l'afficher) ; « Générer » la remplace après confirmation (« Toutes les radios devront être reprogrammées. Continuer ? »).

### Liste des radios (tableau)

Colonnes : `#`, `Nom`, `Rôle`, `IP` (`192.168.1.x`), `Amont`, `Nb périphériques`. Lecture seule ; la sélection d'une ligne affiche son formulaire à droite.

| Bouton | Action |
|---|---|
| + Ajouter | Ajoute une radio en fin de liste : nom `RADIO<n>`, rôle remote, amont = la base, `ip_octet` = plus petit libre ≥ 101, MAINV DI8 actif, aucun périphérique. Refusé au-delà de 17 radios. |
| Supprimer | Confirmation. Interdit sur la base. Si d'autres radios avaient celle-ci comme amont, leur amont devient la base. |
| ▲ / ▼ | Déplace la radio. La base reste toujours en position 1 (boutons grisés pour elle et pour la position 2 avec ▲). |

### Formulaire « Radio sélectionnée »

| Libellé | Contrôle | Clé |
|---|---|---|
| Nom | champ texte (20 car. max) | `nom` |
| Rôle | liste : Base / Repeater / Remote. « Base » n'est proposé que pour la radio n° 1, qui ne peut pas changer de rôle. **Passage en Repeater** : `ip_octet` devient le plus petit nombre libre ≥ 120. **Passage de Repeater à Remote** : `ip_octet` devient le plus petit nombre libre ≥ 101. L'utilisateur peut ensuite modifier l'IP à la main | `role` |
| Amont | liste des radios de rôle Base ou Repeater (sauf elle-même). Masqué pour la base | `amont` |
| Adresse IP | `192.168.1.` + champ numérique 100–254 | `ip_octet` |
| Puissance | case « Utiliser la puissance générale » (cochée = `null`) + champ 10–40 | `puissance_dbm` |
| Titre de page web | champ texte | `titre_page` |
| Description | champ texte | `description` |
| Présence secteur (MAINV) | case + liste DI1–DI8 (défaut DI8) | `mainv` |
| Tension batterie | liste : « Borne BAT de la radio (30007) » (défaut, clé supprimée), « AI1 0-20 V (30009) » (`1`), « AI2 0-20 V (30010) » (`2`). Une AI prise par un radar ou une entrée analogique est grisée avec le nom de l'occupant, ex. « AI1 0-20 V (30009) (RADAR1) ». Infobulle : « À utiliser quand la radio est alimentée par un convertisseur : la batterie est câblée sur l'entrée (AI+ → BAT+, AI- → BAT-) et lue en 0-20 V. La campbell convertit alors la valeur par (brut − 8192) / 2048. » Dans la fenêtre d'un périphérique, l'AI choisie est grisée avec « (batterie) » | `batterie_ai` |
| Inverser toutes les entrées | case | `inversion_entrees` |
| Inverser toutes les sorties | case | `inversion_sorties` |

**Renommage** : le nom est appliqué quand l'utilisateur quitte le champ ou appuie sur Entrée (`editingFinished`), **pas à chaque frappe**. À ce moment :
1. si le nouveau nom est vide ou déjà pris par une autre radio, remettre l'ancien nom et afficher « Nom vide ou déjà utilisé » ;
2. sinon, remplacer l'`amont` de toutes les radios qui référençaient l'ancien nom ;
3. rafraîchir **tout** le tableau des radios (colonne Amont des autres lignes comprise) et la liste Amont du formulaire.

### Périphériques de la radio

Tableau : `Type` (libellé), `Nom`, `Câblage` (ex. `DI3-DI5`, `DO1/DO2`, `AI1 — seuil 12 mA`, `AI2 — 0-20 mA`, `AI2 — 0-20 V`, `AI4 — 0-5 V`, `AO1`), boutons Modifier / Supprimer.

« + Ajouter un périphérique » ouvre une boîte de dialogue :

1. Liste **Type** (libellés de la table de `03_Modele_de_donnees.md`). Tous les types sont proposés pour toutes les radios, **base comprise** (y compris Radar).
2. Champ **Nom** prérempli : `CABLE<n>`, `LIDAR`, `F<n>` (n = numéro du feu sur tout le site), `SIRENE`, `FLASH`, `CAM`, `SPOT`, `RADAR<n>`, `DO<n>`, `DI<n>`, `AI<n>` (entrée analogique), `AO<n>` (sortie analogique)…
3. Champs de câblage selon le type :

| Type | Champs affichés |
|---|---|
| CABLE, ALARME_BT, ENTREE | Entrée : liste DI1–DI8 |
| LIDAR3 | Première entrée : DI1–DI6 ; les 3 entrées suivantes sont proposées (modifiables une par une) |
| LIDAR6 | Première entrée : DI1–DI3 ; idem pour 6 entrées |
| FEU | 4 listes DO1–DO8 avec le choix « aucune » : **Sortie rouge**, **Sortie orange clignotant**, **Sortie orange fixe**, **Sortie verte**. Valeurs proposées à l'ajout : rouge DO1, orange clignotant DO2, orange fixe « aucune », verte « aucune ». Le rouge et au moins un des deux oranges sont obligatoires (contrôlé par `M.valider`) |
| SIRENE, FLASH, SIRENE_FLASH, CAMERA, SPOT, SORTIE | Sortie : DO1–DO8 |
| CAMERA_SPOT | Sortie caméra, Sortie spot : DO1–DO8 |
| RADAR | Entrée analogique : AI1–AI4 ; case **Échelle** (cochée par défaut) avec **Mesure à 4 mA** (défaut 0), **Mesure à 20 mA** (défaut 1000) et **Unité** (défaut `cm`) ; Seuil haut, Hystérésis et Variation déclenchant un envoi : saisis **dans l'unité** si l'échelle est cochée (conversion par `M.unite_vers_ma`, stockés en mA), sinon en mA (seuil 4,1–19,9, hystérésis et variation défaut 0,8) ; Intervalle minimal entre envois (s, défaut 10) |
| ENTREE_ANA | **Mode** : Courant 0-20 mA (défaut) / Tension (AI1/AI2 0-20 V, AI3/AI4 0-5 V). **Entrée** : AI1–AI4 dans les deux modes. Case **Échelle** (décochée par défaut) avec **Valeur basse** et **Valeur haute**, libellées selon le mode et l'entrée (mises à jour au changement) : « Valeur à 4 mA / 20 mA » en courant, « Valeur à 0 V / 20 V » sur AI1/AI2 en tension, « Valeur à 0 V / 5 V » sur AI3/AI4 en tension ; et **Unité**. Échelle décochée : `mesure_bas`, `mesure_haut` et `unite` ne sont pas écrits. Groupe repliable **Réglages avancés de la radio** (replié par défaut, déplié à l'ouverture si le périphérique a déjà ces réglages) : case **Étalonnage** (décochée par défaut ; **grisée et décochée sur AI1 et AI2**, bulle « AI1/AI2 : Span toujours 2048 ») avec **Registre bas** (défaut 8192), **Registre haut** (49152), **Valeur basse** (0), **Valeur haute** (5 en tension, 20 en courant) et « Span calculé : … » en lecture seule ; cochée, elle décoche et grise **Échelle** mais laisse **Unité** (défaut `V`) ; case **Alarme de la radio** (décochée par défaut) avec **Seuil bas**, **Seuil haut** et case **Fenêtre**. L'**Alarme de la radio** reste disponible sur toutes les entrées. Case décochée : clé `etalonnage` ou `alarme_radio` absente. Câblage : `AI2 — 0-20 V`, `AI4 — 0-5 V`, `AI4 — tension, étalonnage` |
| SORTIE_ANA | **Sortie** : AO1–AO2. Case **Échelle** (décochée par défaut) avec **Valeur à 4 mA**, **Valeur à 20 mA**, **Unité** |

Dans les listes DI/DO/AI/AO, les entrées et sorties déjà prises par un autre périphérique (ou par MAINV ; une AI est prise par un radar ou par une entrée analogique) apparaissent grisées avec le nom de l'occupant entre parenthèses.

4. OK → ajoute l'élément à `peripheriques` ; Annuler → rien.

### Bouton « Générer la configuration »

1. `erreurs = M.valider(projet)`.
2. Si la liste n'est pas vide : boîte « Configuration incomplète » listant les erreurs (une par ligne), rester en page 1.
3. Sinon :
   1. `projet, niveau = M.preparer_generation(projet)` : calcule la nouvelle version (voir `03_Modele_de_donnees.md`, « Version de configuration ») ;
   2. `plan = M.calculer_plan(projet)`, garder `plan` en mémoire, remplir la page 2, basculer sur l'onglet 2 ;
   3. mettre à jour l'affichage **Version de configuration** ;
   4. Après une génération réussie, si le projet a changé (première génération, ou version incrémentée) : marquer le projet « non enregistré » (`*`), car `derniere_generation` et la version doivent être enregistrées. Une nouvelle génération sans aucune modification ne marque pas le projet. Afficher dans tous les cas dans la barre d'état (8 s) « Configuration générée — version V<x.y> (modification majeure | mineure | aucune modification) ».
   5. Si `plan['avertissements']` n'est pas vide : boîte d'information « Configuration générée avec des remarques » listant les messages (un par ligne). La génération reste valide.

   **Important :** la version et `derniere_generation` sont stockées dans le `.elpro.json`. Si l'utilisateur n'enregistre pas le projet après une génération, la génération suivante repartira de l'ancienne référence. À la fermeture ou à « Nouveau »/« Ouvrir », la demande de confirmation habituelle (« modifications non enregistrées ») couvre ce cas.

### Validation en direct (confort)

À chaque modification, appeler `M.valider(projet)` et afficher le nombre d'erreurs dans la barre d'état (« 3 erreurs — cliquer pour voir »). Ne bloque aucune saisie.
