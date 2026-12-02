# -*- coding: utf-8 -*-
# Copyright (c) 2026 Geoazimut SàRL (https://geoazimut.com). Tous droits réservés.
"""Boîte d'ajout / modification d'un périphérique, et utilitaires d'affichage associés.
Aucune règle métier ici : seules les plages de saisie de 03_Modele_de_donnees.md sont appliquées,
la validation reste faite par elpro_engine.valider()."""
import os, re

from PySide6.QtCore import Qt, QRegularExpression
from PySide6.QtGui import QStandardItemModel, QStandardItem, QRegularExpressionValidator, QPixmap
from PySide6.QtWidgets import (QDialog, QFormLayout, QVBoxLayout, QComboBox, QLineEdit, QDoubleSpinBox,
                               QSpinBox, QDialogButtonBox, QWidget, QLabel, QHBoxLayout, QPushButton,
                               QPlainTextEdit, QMessageBox, QCheckBox, QToolButton)

import elpro_engine as M
from version import APP_VERSION, APP_COPYRIGHT, APP_WEBSITE

# Libellés à afficher, dans l'ordre de la table de 03_Modele_de_donnees.md
LIBELLES = {
    'CABLE': 'Câble (détection)',
    'LIDAR3': 'Lidar 3 sorties',
    'LIDAR6': 'Lidar 6 sorties',
    'ALARME_BT': 'Alarme bouton/BT',
    'ENTREE': 'Entrée générique',
    'RADAR': 'Radar (4-20 mA)',
    'FEU': 'Feu',
    'SIRENE': 'Sirène',
    'FLASH': 'Flash',
    'SIRENE_FLASH': 'Sirène + flash (1 sortie)',
    'CAMERA': 'Caméra',
    'SPOT': 'Spot',
    'CAMERA_SPOT': 'Caméra + spot (1 commande)',
    'SORTIE': 'Sortie générique',
    'ENTREE_ANA': 'Entrée analogique (mesure)',
    'SORTIE_ANA': 'Sortie analogique 4-20 mA',
}
ENTREES_SIMPLES = ('CABLE', 'ALARME_BT', 'ENTREE')
LIDARS = {'LIDAR3': 3, 'LIDAR6': 6}
SORTIES_SIMPLES = ('SIRENE', 'FLASH', 'SIRENE_FLASH', 'CAMERA', 'SPOT', 'SORTIE')
# Sorties d'un feu : (clé JSON, libellé de la liste, abréviation de la colonne Câblage)
SORTIES_FEU = (('do_rouge', 'Sortie rouge', 'R'), ('do_orange_cli', 'Sortie orange clignotant', 'OC'),
               ('do_orange_fixe', 'Sortie orange fixe', 'OF'), ('do_vert', 'Sortie verte', 'V'))
# Seuils du radar, enregistrés en mA : (clé JSON, libellé, plage en mA, défaut en mA, écart ?)
SEUILS_RADAR = (('seuil_haut_ma', 'Seuil haut', (4.1, 19.9), 12.0, False),
                ('hysteresis_ma', 'Hystérésis', (0.1, 15.8), 0.8, True),
                ('variation_ma', 'Variation déclenchant un envoi', (0.1, 8.0), 0.8, True))
ECHELLE_DEFAUT = {'mesure_4ma': 0.0, 'mesure_20ma': 1000.0, 'unite': 'cm'}
# Entrée analogique : libellé du mode ; AI1-AI4 dans les deux modes (tension : AI1/AI2 0-20 V, AI3/AI4 0-5 V)
MODES_ANA = {'courant': 'Courant 0-20 mA', 'tension': 'Tension (AI1/AI2 0-20 V, AI3/AI4 0-5 V)'}
# Valeur haute proposée pour l'étalonnage d'une entrée analogique (5 V en tension, 20 mA en courant)
ETALONNAGE_HAUT = {'courant': 20.0, 'tension': 5.0}
NOM_FIXE = {'LIDAR3': 'LIDAR', 'LIDAR6': 'LIDAR', 'ALARME_BT': 'BT_ALARME', 'SIRENE': 'SIRENE', 'FLASH': 'FLASH',
            'SIRENE_FLASH': 'SIRENE_FLASH', 'CAMERA': 'CAM', 'SPOT': 'SPOT', 'CAMERA_SPOT': 'CAM'}


def nombre_fr(x):
    """12.0 -> '12' ; 12.5 -> '12,5'."""
    return f'{x:g}'.replace('.', ',') if isinstance(x, (int, float)) else str(x)


def _plage(prefixe, valeurs):
    v = [x for x in valeurs if x is not None]
    if len(v) > 1 and v == list(range(v[0], v[0] + len(v))):
        return f'{prefixe}{v[0]}-{prefixe}{v[-1]}'
    return ', '.join(f'{prefixe}{x}' for x in v)


def gamme_ana(mode, ai):
    """Gamme de l'entrée : '0-20 mA', '0-20 V' (AI1/AI2) ou '0-5 V' (AI3/AI4)."""
    return '0-20 mA' if mode != 'tension' else f"0-{M.points_ai({'mode': mode, 'ai': ai})[3]} V"


def libelles_echelle_ana(mode, ai):
    """Libellés des valeurs d'échelle : « Valeur à 4 mA / 20 mA », « à 0 V / 20 V » ou « à 0 V / 5 V »."""
    _r1, _r2, bas, haut, u = M.points_ai({'mode': mode, 'ai': ai})
    return f'Valeur à {nombre_fr(bas)} {u}', f'Valeur à {nombre_fr(haut)} {u}'


def texte_cablage(p):
    """Résumé du câblage d'un périphérique pour le tableau de la page 1."""
    t = p.get('type')
    if t in ENTREES_SIMPLES or t in LIDARS:
        return _plage('DI', p.get('di', []))
    if t == 'RADAR':
        seuil = p.get('seuil_haut_ma')
        if p.get('mesure_20ma') is not None and p.get('mesure_4ma') is not None and seuil is not None:
            u = p.get('unite', 'cm')
            return (f"AI{p.get('ai')} · {p['mesure_4ma']:g}–{p['mesure_20ma']:g} {u} · "
                    f"seuil {round(M.ma_vers_unite(seuil, p), 1):g} {u}")
        return f"AI{p.get('ai')} · seuil {seuil:.1f} mA" if isinstance(seuil, (int, float)) else f"AI{p.get('ai')}"
    if t == 'FEU':
        return ' · '.join(f'{abr} DO{p[cle]}' for cle, _l, abr in SORTIES_FEU if p.get(cle) is not None)
    if t == 'CAMERA_SPOT':
        return f"DO{p.get('do_camera')}/DO{p.get('do_spot')}"
    if t in SORTIES_SIMPLES:
        return f"DO{p.get('do')}"
    if t == 'ENTREE_ANA':
        if p.get('etalonnage'):
            return f"AI{p.get('ai')} — {p.get('mode', 'courant')}, étalonnage"
        return f"AI{p.get('ai')} — {gamme_ana(p.get('mode', 'courant'), p.get('ai'))}"
    if t == 'SORTIE_ANA':
        return f"AO{p.get('ao')}"
    return ''


def occupations(radio, sauf=None):
    """Entrées/sorties déjà prises dans la radio : ({di: nom}, {do: nom}, {ai: nom}, {ao: nom}).
    `sauf` = index du périphérique à ignorer (celui qu'on modifie), 'MAINV' ou 'BATTERIE'."""
    di, do, ai, ao = {}, {}, {}, {}
    mv = radio.get('mainv') or {}
    if mv.get('actif') and sauf != 'MAINV':
        di[mv.get('di', 8)] = 'MAINV'
    ba = radio.get('batterie_ai')
    if ba and sauf != 'BATTERIE':
        ai[ba] = 'batterie'
    for i, p in enumerate(radio.get('peripheriques', [])):
        if i == sauf:
            continue
        nom = p.get('nom', '')
        for d in p.get('di', []) if p.get('type') in M.TYPES_ENTREE else []:
            di.setdefault(d, nom)
        for d in M.sorties_du_periph(p):
            if d is not None:
                do.setdefault(d, nom)
        if p.get('type') in ('RADAR', 'ENTREE_ANA') and p.get('ai') is not None:
            ai.setdefault(p['ai'], nom)
        if p.get('type') == 'SORTIE_ANA' and p.get('ao') is not None:
            ao.setdefault(p['ao'], nom)
    return di, do, ai, ao


def remplir_combo(cb, prefixe, valeurs, occupes, aucune=False):
    """Remplit une liste DI/DO/AI ; les entrées occupées sont grisées avec le nom de l'occupant."""
    m = QStandardItemModel(cb)
    if aucune:
        it = QStandardItem('aucune'); it.setData(None, Qt.UserRole); m.appendRow(it)
    for v in valeurs:
        it = QStandardItem(f'{prefixe}{v}' + (f' ({occupes[v]})' if v in occupes else ''))
        it.setData(v, Qt.UserRole)
        if v in occupes:
            it.setEnabled(False)
        m.appendRow(it)
    cb.setModel(m)


def choisir(cb, valeur):
    i = cb.findData(valeur, Qt.UserRole)
    if i >= 0:
        cb.setCurrentIndex(i)


def premier_libre(valeurs, occupes, aussi=()):
    for v in valeurs:
        if v not in occupes and v not in aussi:
            return v
    return valeurs[0]


class DialoguePeripherique(QDialog):
    def __init__(self, parent, projet, radio, index=None):
        super().__init__(parent)
        self.projet, self.radio, self.index = projet, radio, index
        self.setWindowTitle('Modifier le périphérique' if index is not None else 'Ajouter un périphérique')
        self.setMinimumWidth(420)
        self.occ_di, self.occ_do, self.occ_ai, self.occ_ao = occupations(radio, sauf=index)
        existant = radio['peripheriques'][index] if index is not None else None
        self.nom_saisi = existant is not None          # le nom proposé n'est plus remplacé une fois saisi

        self.cb_type = QComboBox()
        for t, lib in LIBELLES.items():          # tous les types pour toutes les radios, base comprise
            self.cb_type.addItem(lib, t)
        self.ed_nom = QLineEdit()
        self.ed_nom.setMaxLength(15)
        self.ed_nom.setValidator(QRegularExpressionValidator(QRegularExpression(r'[A-Za-z0-9_]{0,15}'), self))
        self.ed_nom.textEdited.connect(self._nom_edite)

        haut = QFormLayout()
        haut.addRow('Type', self.cb_type)
        haut.addRow('Nom', self.ed_nom)
        self.zone = QWidget()
        self.form = QFormLayout(self.zone)
        self.form.setContentsMargins(0, 0, 0, 0)
        boutons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        boutons.button(QDialogButtonBox.Ok).setText('OK')
        boutons.button(QDialogButtonBox.Cancel).setText('Annuler')
        boutons.accepted.connect(self.accept)
        boutons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(haut)
        titre = QLabel('<b>Câblage</b>')
        lay.addWidget(titre)
        lay.addWidget(self.zone)
        lay.addStretch(1)
        lay.addWidget(boutons)

        self.champs = {}
        if existant:
            choisir(self.cb_type, existant.get('type'))
            self._creer_champs(existant.get('type'), existant)
            self.ed_nom.setText(existant.get('nom', ''))
        else:
            self._creer_champs(self.cb_type.currentData(), None)
        self.cb_type.currentIndexChanged.connect(lambda _: self._creer_champs(self.cb_type.currentData(), None))

    # ---------------------------------------------------------------- nom proposé
    def _nom_edite(self, _):
        self.nom_saisi = True

    def _noms_radio(self):
        return {p.get('nom') for i, p in enumerate(self.radio.get('peripheriques', [])) if i != self.index}

    def _unique(self, base, numerote=False, depart=1):
        noms = self._noms_radio()
        if numerote:
            n = depart
            while f'{base}{n}' in noms:
                n += 1
            return f'{base}{n}'
        if base not in noms:
            return base
        n = 2
        while f'{base}{n}' in noms:
            n += 1
        return f'{base}{n}'

    def _nom_propose(self, t):
        if t == 'CABLE':
            return self._unique('CABLE', True)
        if t == 'FEU':
            feux = {p.get('nom') for r in self.projet['radios'] for p in r.get('peripheriques', []) if p.get('type') == 'FEU'}
            n = sum(1 for r in self.projet['radios'] for p in r.get('peripheriques', []) if p.get('type') == 'FEU') + 1
            while f'F{n}' in feux or f'F{n}' in self._noms_radio():
                n += 1
            return f'F{n}'
        if t == 'RADAR':
            nb = sum(1 for p in self.radio.get('peripheriques', []) if p.get('type') == 'RADAR')
            return self._unique('RADAR', True, nb + 1)
        if t == 'ENTREE':
            return self._unique(f"DI{self.champs['di0'].currentData()}")
        if t == 'SORTIE':
            return self._unique(f"DO{self.champs['do'].currentData()}")
        if t == 'ENTREE_ANA':
            return self._unique(f"AI{self.champs['ai'].currentData()}")
        if t == 'SORTIE_ANA':
            return self._unique(f"AO{self.champs['ao'].currentData()}")
        return self._unique(NOM_FIXE.get(t, t))

    def _proposer_nom(self):
        if not self.nom_saisi:
            self.ed_nom.setText(self._nom_propose(self.type))

    # ---------------------------------------------------------------- champs de câblage
    def _combo(self, libelle, cle, prefixe, valeurs, occupes, aucune=False):
        cb = QComboBox()
        remplir_combo(cb, prefixe, valeurs, occupes, aucune)
        self.form.addRow(libelle, cb)
        self.champs[cle] = cb
        return cb

    def _spin(self, libelle, cle, mini, maxi, pas, defaut, decimales=1, suffixe='', form=None):
        if decimales:
            sp = QDoubleSpinBox(); sp.setDecimals(decimales); sp.setSingleStep(pas)
        else:
            sp = QSpinBox()
        sp.setRange(mini, maxi)
        sp.setValue(defaut)
        sp.setSuffix(suffixe)
        (form or self.form).addRow(libelle, sp)
        self.champs[cle] = sp
        return sp

    def _creer_champs(self, t, p):
        self.type = t
        while self.form.rowCount():
            self.form.removeRow(0)
        self.champs = {}
        DI, DO, AI = list(range(1, 9)), list(range(1, 9)), list(range(1, 5))
        if t in ENTREES_SIMPLES:
            cb = self._combo('Entrée', 'di0', 'DI', DI, self.occ_di)
            choisir(cb, p['di'][0] if p and p.get('di') else premier_libre(DI, self.occ_di))
            if t == 'ENTREE':
                cb.currentIndexChanged.connect(lambda _: self._proposer_nom())
        elif t in LIDARS:
            n = LIDARS[t]
            debuts = list(range(1, 9 - n + 1))
            cb0 = self._combo('Première entrée', 'premiere', 'DI', debuts, self.occ_di)
            for k in range(n):
                self._combo(f'Entrée {k + 1}', f'di{k}', 'DI', DI, self.occ_di)
            if p and len(p.get('di', [])) == n:
                choisir(cb0, p['di'][0])
                for k, d in enumerate(p['di']):
                    choisir(self.champs[f'di{k}'], d)
            else:
                libre = next((d for d in debuts if all(x not in self.occ_di for x in range(d, d + n))),
                             premier_libre(debuts, self.occ_di))
                choisir(cb0, libre)
                self._suite_lidar(n)
            cb0.currentIndexChanged.connect(lambda _: self._suite_lidar(n))
        elif t == 'FEU':
            cbs = {cle: self._combo(lib, cle, 'DO', DO, self.occ_do, aucune=True) for cle, lib, _a in SORTIES_FEU}
            if p:
                for cle, cb in cbs.items():
                    choisir(cb, p.get(cle))
            else:           # proposé : rouge et orange clignotant sur les premières sorties libres, le reste « aucune »
                a = premier_libre(DO, self.occ_do)
                choisir(cbs['do_rouge'], a)
                choisir(cbs['do_orange_cli'], premier_libre(DO, self.occ_do, (a,)))
                choisir(cbs['do_orange_fixe'], None); choisir(cbs['do_vert'], None)
        elif t in SORTIES_SIMPLES:
            cb = self._combo('Sortie', 'do', 'DO', DO, self.occ_do)
            choisir(cb, p.get('do') if p else premier_libre(DO, self.occ_do))
            if t == 'SORTIE':
                cb.currentIndexChanged.connect(lambda _: self._proposer_nom())
        elif t == 'CAMERA_SPOT':
            c = self._combo('Sortie caméra', 'do_camera', 'DO', DO, self.occ_do)
            s = self._combo('Sortie spot', 'do_spot', 'DO', DO, self.occ_do)
            if p:
                choisir(c, p.get('do_camera')); choisir(s, p.get('do_spot'))
            else:
                a = premier_libre(DO, self.occ_do); choisir(c, a); choisir(s, premier_libre(DO, self.occ_do, (a,)))
        elif t == 'RADAR':
            cb = self._combo('Entrée analogique', 'ai', 'AI', AI, self.occ_ai)
            choisir(cb, p.get('ai') if p else premier_libre(AI, self.occ_ai))
            self._champs_radar(p)
        elif t == 'ENTREE_ANA':
            mode = QComboBox()
            for k, lib in MODES_ANA.items():
                mode.addItem(lib, k)
            choisir(mode, p.get('mode', 'courant') if p else 'courant')
            self.form.addRow('Mode', mode)
            self.champs['mode'] = mode
            cb = self._combo('Entrée', 'ai', 'AI', [], {})
            self._entrees_ana(p.get('ai') if p else None)
            mode.currentIndexChanged.connect(lambda _: self._mode_ana_modifie())
            cb.currentIndexChanged.connect(lambda _: self._entree_ana_modifiee())
            self._champs_echelle_ana(p)
            self._reglages_avances_ana(p)
        elif t == 'SORTIE_ANA':
            cb = self._combo('Sortie', 'ao', 'AO', [1, 2], self.occ_ao)
            choisir(cb, p.get('ao') if p else premier_libre([1, 2], self.occ_ao))
            cb.currentIndexChanged.connect(lambda _: self._proposer_nom())
            self._champs_echelle_ana(p)
        if p is None:
            self._proposer_nom()

    # ---------------------------------------------------------------- radar : échelle et seuils
    def _champs_radar(self, p):
        """Échelle facultative (nouveau radar : cochée ; radar existant sans échelle : décochée) et seuils.
        Les seuils sont gardés en mA dans self._ma et ne changent que si l'utilisateur les modifie ;
        avec une échelle, ils sont affichés et saisis dans l'unité."""
        self._maj_seuils = True
        avec = p is None or p.get('mesure_20ma') is not None
        ech = {k: (p.get(k, v) if p and avec else v) for k, v in ECHELLE_DEFAUT.items()}
        ck = QCheckBox(); ck.setChecked(avec)
        self.form.addRow('Échelle', ck)
        self.champs['echelle'] = ck
        for cle, lib in (('mesure_4ma', 'Mesure à 4 mA'), ('mesure_20ma', 'Mesure à 20 mA')):
            sp = self._spin(lib, cle, -99999.0, 99999.0, 1.0, float(ech[cle]))
            sp.valueChanged.connect(self._echelle_modifiee)
        ed = QLineEdit(ech['unite'] or ''); ed.setMaxLength(8)
        ed.textChanged.connect(self._echelle_modifiee)
        self.form.addRow('Unité', ed)
        self.champs['unite'] = ed
        ck.toggled.connect(self._echelle_modifiee)
        self._ma = {cle: float(p.get(cle, defaut)) if p else defaut for cle, _l, _p, defaut, _e in SEUILS_RADAR}
        for cle, lib, _plage, _d, _e in SEUILS_RADAR:
            sp = self._spin(lib, cle, 0.0, 1.0, 0.1, 0.0)
            sp.valueChanged.connect(lambda v, c=cle: self._seuil_saisi(c, v))
        self._spin('Intervalle minimal entre envois', 'tmin_s', 1, 3600, 1, p.get('tmin_s', 10) if p else 10,
                   decimales=0, suffixe=' s')
        self._maj_seuils = False
        self._echelle_modifiee()

    def _echelle(self):
        """Échelle saisie {'mesure_4ma', 'mesure_20ma', 'unite'}, ou None si la case est décochée."""
        c = self.champs
        if not c['echelle'].isChecked():
            return None
        mesure = lambda v: int(v) if float(v).is_integer() else v          # 1000.0 -> 1000 dans le JSON
        return {'mesure_4ma': mesure(c['mesure_4ma'].value()), 'mesure_20ma': mesure(c['mesure_20ma'].value()),
                'unite': c['unite'].text()}

    def _echelle_modifiee(self, *_):
        """Réaffiche les seuils (gardés en mA) dans l'unité de l'échelle, ou en mA."""
        if self._maj_seuils:
            return
        ech = self._echelle()
        for cle in ('mesure_4ma', 'mesure_20ma', 'unite'):
            self.champs[cle].setEnabled(ech is not None)
        ok = ech is not None and ech['mesure_20ma'] != ech['mesure_4ma']
        self._maj_seuils = True
        for cle, _lib, (mini, maxi), _d, ecart in SEUILS_RADAR:
            sp = self.champs[cle]
            if ok:
                if ecart:       # écart : proportionnel à l'étendue de l'échelle
                    f = abs(ech['mesure_20ma'] - ech['mesure_4ma']) / 16.0
                    bornes, val = (mini * f, maxi * f), self._ma[cle] * f
                else:
                    bornes, val = (M.ma_vers_unite(mini, ech), M.ma_vers_unite(maxi, ech)), M.ma_vers_unite(self._ma[cle], ech)
                sp.setRange(min(bornes), max(bornes)); sp.setSingleStep(1.0)
                sp.setSuffix(f" {ech['unite']}" if ech['unite'] else '')
            else:
                sp.setRange(mini, maxi); sp.setSingleStep(0.1); sp.setSuffix(' mA')
                val = self._ma[cle]
            sp.setValue(val)
        self._maj_seuils = False

    def _seuil_saisi(self, cle, valeur):
        """Seuil modifié par l'utilisateur : nouvelle valeur en mA, arrondie à 0,01 mA."""
        if self._maj_seuils:
            return
        ech = self._echelle()
        if ech is None or ech['mesure_20ma'] == ech['mesure_4ma']:
            ma = valeur
        elif cle == 'seuil_haut_ma':
            ma = M.unite_vers_ma(valeur, ech)
        else:
            ma = valeur * 16.0 / abs(ech['mesure_20ma'] - ech['mesure_4ma'])
        self._ma[cle] = round(ma, 2)

    # ---------------------------------------------------------------- entrée / sortie analogique
    def _entrees_ana(self, ai=None):
        """Liste des AI (AI1-AI4 dans les deux modes) ; garde `ai` si proposée."""
        cb = self.champs['ai']
        valeurs = [1, 2, 3, 4]
        cb.blockSignals(True)
        remplir_combo(cb, 'AI', valeurs, self.occ_ai)
        choisir(cb, ai if ai in valeurs else premier_libre(valeurs, self.occ_ai))
        cb.blockSignals(False)

    def _mode_ana_modifie(self):
        if not self.champs['etalonnage'].isChecked():
            self.champs['eng_haut'].setValue(ETALONNAGE_HAUT[self.champs['mode'].currentData()])
        self._entree_ana_modifiee()

    def _entree_ana_modifiee(self):
        """Mode ou entrée changé : libellés de l'échelle (0-20 mA, 0-20 V ou 0-5 V), étalonnage, nom proposé."""
        bas, haut = libelles_echelle_ana(self.champs['mode'].currentData(), self.champs['ai'].currentData())
        self.form.labelForField(self.champs['mesure_bas']).setText(bas)
        self.form.labelForField(self.champs['mesure_haut']).setText(haut)
        self._etats_ana()
        self._proposer_nom()

    def _champs_echelle_ana(self, p):
        """Échelle facultative (décochée par défaut) : valeur basse, valeur haute, unité. Aucun seuil."""
        avec = bool(p) and p.get('mesure_haut') is not None
        ck = QCheckBox(); ck.setChecked(avec)
        self.form.addRow('Échelle', ck)
        self.champs['echelle'] = ck
        mode = self.champs['mode'].currentData() if 'mode' in self.champs else 'courant'
        ai = self.champs['ai'].currentData() if 'ai' in self.champs else None
        for cle, lib, defaut in zip(('mesure_bas', 'mesure_haut'), libelles_echelle_ana(mode, ai), (0.0, 100.0)):
            self._spin(lib, cle, -99999.0, 99999.0, 1.0, float(p.get(cle, defaut)) if avec else defaut)
        ed = QLineEdit(p.get('unite', '') if avec else ''); ed.setMaxLength(8)
        self.form.addRow('Unité', ed)
        self.champs['unite'] = ed

        ck.toggled.connect(self._etats_ana)
        self._etats_ana()

    def _etats_ana(self, *_):
        """Champs actifs : l'étalonnage remplace l'échelle (case grisée) mais garde l'unité."""
        c = self.champs
        if 'etalonnage' in c:           # AI1/AI2 : Span toujours 2048, pas d'étalonnage (v2.4)
            a12 = c['ai'].currentData() in (1, 2)
            if a12:
                c['etalonnage'].setChecked(False)
            c['etalonnage'].setEnabled(not a12)
            c['etalonnage'].setToolTip('AI1/AI2 : Span toujours 2048' if a12 else '')
        et = 'etalonnage' in c and c['etalonnage'].isChecked()
        if et:
            c['echelle'].setChecked(False)
        c['echelle'].setEnabled(not et)
        for cle in ('mesure_bas', 'mesure_haut'):
            c[cle].setEnabled(c['echelle'].isChecked())
        c['unite'].setEnabled(c['echelle'].isChecked() or et)
        if 'etalonnage' not in c:
            return
        for cle in ('reg_bas', 'reg_haut', 'eng_bas', 'eng_haut'):
            c[cle].setEnabled(et)
        for cle in ('al_bas', 'al_haut', 'fenetre'):
            c[cle].setEnabled(c['alarme_radio'].isChecked())
        self._span_ana()

    def _reglages_avances_ana(self, p):
        """Groupe repliable « Réglages avancés de la radio » : étalonnage (Zero/Span) et seuils d'alarme de l'E/S.
        Replié par défaut, déplié si le périphérique a déjà ces réglages ; case décochée = clé absente du JSON."""
        p = p or {}
        et, al = p.get('etalonnage') or {}, p.get('alarme_radio') or {}
        bt = QToolButton(); bt.setText('Réglages avancés de la radio'); bt.setCheckable(True)
        bt.setToolButtonStyle(Qt.ToolButtonTextBesideIcon); bt.setAutoRaise(True)
        zone = QWidget(); form = QFormLayout(zone); form.setContentsMargins(16, 0, 0, 0)
        self.form.addRow(bt)
        self.form.addRow(zone)
        self.champs['avances'] = bt

        ck = QCheckBox(); ck.setChecked(bool(et)); form.addRow('Étalonnage', ck)
        self.champs['etalonnage'] = ck
        mode = self.champs['mode'].currentData()
        for cle, lib, defaut in (('reg_bas', 'Registre bas', 8192), ('reg_haut', 'Registre haut', 49152)):
            self._spin(lib, cle, 0, 65535, 1, int(et.get(cle, defaut)), decimales=0, form=form)
        for cle, lib, defaut in (('eng_bas', 'Valeur basse', 0.0), ('eng_haut', 'Valeur haute', ETALONNAGE_HAUT[mode])):
            self._spin(lib, cle, -99999.0, 99999.0, 1.0, float(et.get(cle, defaut)), decimales=3, form=form)
        span = QLabel(); form.addRow(span)
        self.champs['span'] = span
        if et:
            self.champs['unite'].setText(p.get('unite', 'V'))

        ck_al = QCheckBox(); ck_al.setChecked(bool(al)); form.addRow('Alarme de la radio', ck_al)
        self.champs['alarme_radio'] = ck_al
        self._spin('Seuil bas', 'al_bas', -99999.0, 99999.0, 0.1, float(al.get('bas', 0.0)), decimales=3, form=form)
        self._spin('Seuil haut', 'al_haut', -99999.0, 99999.0, 0.1, float(al.get('haut', 0.0)), decimales=3, form=form)
        fen = QCheckBox(); fen.setChecked(bool(al.get('fenetre', 0))); form.addRow('Fenêtre', fen)
        self.champs['fenetre'] = fen

        def deplier(v):
            bt.setArrowType(Qt.DownArrow if v else Qt.RightArrow)
            zone.setVisible(v)
            self.adjustSize()
        bt.toggled.connect(deplier)
        bt.setChecked(bool(et or al))
        deplier(bt.isChecked())

        def etalonnage_coche(v):
            if v and not self.champs['unite'].text():
                self.champs['unite'].setText('V')
            self._etats_ana()
        ck.toggled.connect(etalonnage_coche)
        ck_al.toggled.connect(self._etats_ana)
        for cle in ('reg_bas', 'reg_haut', 'eng_bas', 'eng_haut'):
            self.champs[cle].valueChanged.connect(self._span_ana)
        self._etats_ana()

    def _etalonnage(self):
        c = self.champs
        mesure = lambda v: int(v) if float(v).is_integer() else v
        return {'reg_bas': c['reg_bas'].value(), 'reg_haut': c['reg_haut'].value(),
                'eng_bas': mesure(c['eng_bas'].value()), 'eng_haut': mesure(c['eng_haut'].value())}

    def _span_ana(self, *_):
        """Span de la radio, calculé par le moteur (lecture seule)."""
        et = self._etalonnage()
        span = M.reglages_ai({'etalonnage': et})['Span'].replace('.', ',') if et['eng_haut'] != et['eng_bas'] else '—'
        self.champs['span'].setText(f'Span calculé : {span}')
        self.champs['span'].setEnabled(self.champs['etalonnage'].isChecked())

    def _suite_lidar(self, n):
        d = self.champs['premiere'].currentData()
        for k in range(n):
            choisir(self.champs[f'di{k}'], d + k)

    # ---------------------------------------------------------------- résultat
    def peripherique(self):
        """Élément à ranger dans radio['peripheriques'] (clés de 03_Modele_de_donnees.md)."""
        t, c = self.type, self.champs
        p = {'type': t, 'nom': self.ed_nom.text()}
        if t in ENTREES_SIMPLES:
            p['di'] = [c['di0'].currentData()]
        elif t in LIDARS:
            p['di'] = [c[f'di{k}'].currentData() for k in range(LIDARS[t])]
        elif t == 'FEU':
            p.update({cle: c[cle].currentData() for cle, _l, _a in SORTIES_FEU})
        elif t in SORTIES_SIMPLES:
            p['do'] = c['do'].currentData()
        elif t == 'CAMERA_SPOT':
            p.update(do_camera=c['do_camera'].currentData(), do_spot=c['do_spot'].currentData())
        elif t == 'RADAR':
            p['ai'] = c['ai'].currentData()
            p.update({cle: self._ma[cle] for cle, _l, _p, _d, _e in SEUILS_RADAR})
            p['tmin_s'] = int(c['tmin_s'].value())
            ech = self._echelle()
            if ech is not None:         # case décochée : les 3 clés d'échelle sont absentes
                p.update(ech)
        elif t in ('ENTREE_ANA', 'SORTIE_ANA'):
            if t == 'ENTREE_ANA':
                p.update(ai=c['ai'].currentData(), mode=c['mode'].currentData())
            else:
                p['ao'] = c['ao'].currentData()
            if c['echelle'].isChecked():  # case décochée : mesure_bas, mesure_haut et unite absentes
                mesure = lambda v: int(v) if float(v).is_integer() else v
                p.update(mesure_bas=mesure(c['mesure_bas'].value()), mesure_haut=mesure(c['mesure_haut'].value()),
                         unite=c['unite'].text())
            if t == 'ENTREE_ANA' and c['etalonnage'].isChecked():
                p.update(etalonnage=self._etalonnage(), unite=c['unite'].text())
            if t == 'ENTREE_ANA' and c['alarme_radio'].isChecked():
                mesure = lambda v: int(v) if float(v).is_integer() else v
                p['alarme_radio'] = {'bas': mesure(c['al_bas'].value()), 'haut': mesure(c['al_haut'].value()),
                                     'fenetre': int(c['fenetre'].isChecked())}
        return p


def site_affiche(url):
    """'https://geoazimut.com' -> 'geoazimut.com'."""
    return re.sub(r'^https?://', '', url).rstrip('/')


class AboutDialog(QDialog):
    """Fenêtre « À propos » : version, copyright, site web, licence et composants tiers.
    Toutes les mentions viennent de version.py ; LICENSE et THIRD_PARTY_NOTICES.md sont lus dans `base`."""
    FICHIERS = {'Licence': 'LICENSE', 'Composants tiers': 'THIRD_PARTY_NOTICES.md'}

    def __init__(self, parent, base):
        super().__init__(parent)
        self.base = base
        self.setWindowTitle("À propos d'ELPRO Config")
        self.setFixedSize(520, 360)     # largeur : 4 boutons, dont « Rechercher les mises à jour… »
        lay = QVBoxLayout(self)
        lay.setSpacing(6)

        def ligne(texte, taille=None, gras=False, lien=False):
            l = QLabel(texte)
            l.setAlignment(Qt.AlignCenter)
            l.setWordWrap(True)
            if taille or gras:
                f = l.font()
                if taille:
                    f.setPointSize(taille)
                f.setBold(gras)
                l.setFont(f)
            if lien:
                l.setTextFormat(Qt.RichText)
                l.setOpenExternalLinks(True)
            lay.addWidget(l)
            return l

        logo = QLabel()
        logo.setAlignment(Qt.AlignCenter)
        logo.setPixmap(QPixmap(os.path.join(base, 'resources', 'app_icon.png'))
                       .scaled(96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        lay.addWidget(logo)
        ligne('ELPRO Config', taille=16, gras=True)
        ligne(f'Version {APP_VERSION}')
        ligne('Génération de configurations standardisées pour radios ELPRO 415U-2-C4.')
        ligne(APP_COPYRIGHT)
        self.lien = ligne(f'<a href="{APP_WEBSITE}">{site_affiche(APP_WEBSITE)}</a>', lien=True)
        ligne('Utilisation gratuite. Reproduction, modification et redistribution interdites sans '
              'autorisation écrite de Geoazimut SàRL.', taille=8)
        ligne('Outil indépendant, non affilié à ELPRO Technologies.', taille=8)
        lay.addStretch(1)

        boutons = QHBoxLayout()
        self.bt_maj = QPushButton('Rechercher les mises à jour…')
        self.bt_maj.clicked.connect(self.rechercher_maj)
        boutons.addWidget(self.bt_maj)
        for texte in self.FICHIERS:
            b = QPushButton(texte)
            b.clicked.connect(lambda _=False, t=texte: self.afficher_fichier(t))
            boutons.addWidget(b)
        boutons.addStretch(1)
        fermer = QPushButton('Fermer')
        fermer.setDefault(True)
        fermer.clicked.connect(self.accept)
        boutons.addWidget(fermer)
        lay.addLayout(boutons)

    def rechercher_maj(self):
        """Ferme l'À propos, puis la fenêtre principale lance la recherche (pas de barre de menus)."""
        self.accept()
        self.parent().rechercher_maj()

    def texte_fichier(self, titre):
        """Contenu de LICENSE / THIRD_PARTY_NOTICES.md embarqué avec l'application ('' si absent)."""
        chemin = os.path.join(self.base, self.FICHIERS[titre])
        try:
            with open(chemin, encoding='utf-8') as f:
                return f.read()
        except OSError:
            return ''

    def afficher_fichier(self, titre):
        texte = self.texte_fichier(titre)
        if not texte:
            QMessageBox.warning(self, titre, f'Fichier introuvable : {self.FICHIERS[titre]}')
            return
        d = QDialog(self)
        d.setWindowTitle(titre)
        d.resize(640, 480)
        v = QVBoxLayout(d)
        zone = QPlainTextEdit(texte)
        zone.setReadOnly(True)
        v.addWidget(zone)
        b = QDialogButtonBox(QDialogButtonBox.Close)
        b.button(QDialogButtonBox.Close).setText('Fermer')
        b.rejected.connect(d.reject)
        v.addWidget(b)
        d.exec()
