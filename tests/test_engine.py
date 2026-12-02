# -*- coding: utf-8 -*-
# Copyright (c) 2026 Geoazimut SàRL (https://geoazimut.com). Tous droits réservés.
"""Tests de recette du moteur. Lancer :  python -m unittest discover -s tests -v   (depuis le dossier livrable)
Tous les tests doivent passer avant toute livraison. Ne pas modifier les fichiers expected_*.json."""
import os, sys, json, re, unittest, tempfile, tarfile
from pathlib import Path
ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, '..', 'engine'))
import elpro_engine as M

EX = os.path.join(ICI, '..', 'examples')


def charger(nom):
    return json.loads(Path(EX, f'{nom}.json').read_text(encoding='utf-8'))


def resume(plan):
    """Partie du plan figée dans expected_*.json (indépendante de la date)."""
    st = []
    for S in plan['stations']:
        st.append({k: S[k] for k in ('nom', 'uid', 'xx', 'role', 'ip', 'amont', 'puissance_dbm', 'ack')} | {
            'reads': S['reads'], 'scatters': [dict(m, paires=[list(p) for p in m['paires']]) for m in S['scatters']],
            'writes': S['writes'], 'failsafe': [list(x) for x in S['failsafe']],
            'iop': [list(l) for l in S['iop']] if S['iop'] else None,
            'noms_io': S['noms_io'], 'nb_tags': len(S['tags']), 'groupes': [list(g) for g in S['groupes']]})
    return json.loads(json.dumps({'T': plan['T'], 'registres': plan['registres'], 'stations': st}))


def simuler_iop(lignes, mem, cycles=1):
    """Interpréteur IO Plus (sous-ensemble utilisé). Sauts I=1 relatifs à la ligne du saut (validé sur radio)."""
    inv = {v: k for k, v in M.OP.items()}
    for _ in range(cycles):
        pc, acc = 0, 0
        while pc < len(lignes):
            op, I, N, _b, v, _c = lignes[pc]; o = inv[op]; arg = v if I else mem.get(v, 0); nxt = pc + 1
            if o == 'LOAD': acc = arg
            elif o == 'STOR': mem[v] = acc
            elif o == 'SET':
                if acc: mem[v] = 1
            elif o == 'RES':
                if acc: mem[v] = 0
            elif o == 'ADD': acc = (acc + arg) & 0xFFFF
            elif o == 'SUB': acc = (acc - arg) & 0xFFFF
            elif o == 'OR': acc = acc | arg
            elif o == 'AND': acc = acc & arg
            elif o == 'XOR': acc = acc ^ arg
            elif o == 'GE': acc = int(acc >= arg)
            elif o == 'LE': acc = int(acc <= arg)
            elif o == 'LT': acc = int(acc < arg)
            elif o == 'NE': acc = int(acc != arg)
            elif o == 'JMP': nxt = pc + v if I else v - 1
            elif o == 'JMP_C':
                if (acc == 0) if N else (acc != 0): nxt = pc + v if I else v - 1
            else: raise AssertionError(o)
            pc = nxt
    return mem


class TestExemples(unittest.TestCase):
    def test_attendus(self):
        for nom in ('demo_site_A', 'demo_site_B'):
            with self.subTest(nom):
                plan = M.calculer_plan(charger(nom))
                att = json.loads(Path(EX, f'expected_{nom}.json').read_text(encoding='utf-8'))
                self.assertEqual(resume(plan), att)

    def test_fichiers(self):
        for nom in ('demo_site_A', 'demo_site_B'):
            with self.subTest(nom), tempfile.TemporaryDirectory() as d:
                plan, fichiers = M.generer_tout(charger(nom), d)
                cdb = Path(fichiers[0]).read_bytes()
                self.assertEqual(cdb[:2], b'\xff\xfe')                       # UTF-16 LE + BOM
                txt = cdb.decode('utf-16')
                self.assertIn('\r\n', txt)                                   # CRLF
                self.assertEqual(len(re.findall(r'<Unit Type="E2CI"', txt)), len(plan['stations']))
                for f in [x for x in fichiers if x.endswith('.sconf')]:
                    with tarfile.open(f) as tf:
                        self.assertEqual(sorted(tf.getnames()), ['Logic.conf', 'Logic.version'])
                        conf = tf.extractfile('Logic.conf').read().decode()
                        self.assertIn('<item name="Enabled"><val><![CDATA[0]]></val></item>', conf)   # livré désactivé
                        for c in re.findall(r'<val><!\[CDATA\[([^\]]*)\]\]></val></tr>', conf):
                            self.assertFalse(set(c) & set('<>&"\''), c)

    def test_iop_base_coherent(self):
        """Chaque bloc comflag additionne exactement les FailReg des lectures de la station ; seuil = nb de lectures."""
        for nom in ('demo_site_A', 'demo_site_B'):
            plan = M.calculer_plan(charger(nom)); B = plan['stations'][0]
            blocs, cur = [], []
            for l in B['iop']:
                cur.append(l)
                if l[0] == M.OP['STOR']: blocs.append(cur); cur = []
            for S in plan['stations'][1:]:
                bl = next(b for b in blocs if b[-1][4] == int(f"151{S['xx']}"))
                lus = sorted(m['fail'] for m in B['reads'] if m['dest'] == S['uid'])
                somme = sorted(l[4] for l in bl if l[0] in (M.OP['LOAD'], M.OP['ADD']))
                seuil = next(l[4] for l in bl if l[0] == M.OP['GE'])
                ou = [l[4] for l in bl if l[0] == M.OP['OR']]
                sg = [m['fail'] for m in B['scatters'] if m['dest'] == S['uid']]
                self.assertEqual(somme, lus); self.assertEqual(seuil, len(lus)); self.assertEqual(ou, sg)

    def test_polling(self):
        for nom in ('demo_site_A', 'demo_site_B'):
            plan = M.calculer_plan(charger(nom)); B = plan['stations'][0]
            per = [m for m in B['reads'] + B['scatters'] if m['periode']]
            offs = sorted(m['offset'] for m in per)
            self.assertEqual(offs, list(range(0, plan['T'], M.CRENEAU_S)))
            self.assertTrue(all(m['periode'] == plan['T'] for m in per))
            fs = [(a, a + c - 1) for a, c in B['failsafe']]
            for m in B['reads'] + B['scatters']:
                if m['fail']: self.assertTrue(any(a <= m['fail'] <= b for a, b in fs), m['nom'])

    def test_radar(self):
        """Comportement du bloc radar : envoi au démarrage, variation, tempo, seuils."""
        plan = M.calculer_plan(charger('demo_site_B'))
        S = next(X for X in plan['stations'] if X['radars']); R = S['radars'][0]
        mem, envois, prec = {}, [], 0
        seq = [20000] * 5 + [20500] * 50 + [22100] * 3 + [33000] * 60 + [31500] * 60 + [31000] * 60
        for t, v in enumerate(seq):
            mem[30000 + R['ai']] = v
            simuler_iop(S['iop'], mem)
            if mem.get(R['force'], 0) != prec:
                envois.append((t, v, mem[R['bloc'] + 2])); prec = mem[R['force']]
        self.assertEqual(envois, [(0, 20000, 0), (55, 22100, 0), (96, 33000, 1), (178, 31000, 0)])

    def test_validation(self):
        p = charger('demo_site_A')
        p['radios'][1]['peripheriques'].append({'type': 'CABLE', 'nom': 'X', 'di': [1]})
        self.assertTrue(any('DI1 déjà utilisée' in e for e in M.valider(p)))
        p = charger('demo_site_A'); p['radios'][2]['ip_octet'] = 101
        self.assertTrue(any('même adresse IP' in e for e in M.valider(p)))
        p = charger('demo_site_A'); p['radios'][0]['role'] = 'remote'
        self.assertTrue(M.valider(p))

    def test_nom_fichier(self):
        self.assertEqual(M.nom_fichier('Demo Site - A'), 'Demo_Site_A')
        self.assertEqual(M.nom_fichier('DEMO_B'), 'DEMO_B')
        self.assertEqual(M.nom_fichier(' -- '), 'projet')
        self.assertEqual(M.nom_fichier('Site Évolène - Hérémence'), 'Site_Evolene_Heremence')   # accents retirés

    def test_cle(self):
        for _ in range(50):
            k = M.generer_cle()
            self.assertEqual(len(k), 24); self.assertFalse(set(k) & set('<>&"\' '))

    def test_import(self):
        with tempfile.TemporaryDirectory() as d:
            plan, f = M.generer_tout(charger('demo_site_A'), d)
            proj, av = M.importer_cdb(f[0])
            self.assertEqual([r['nom'] for r in proj['radios']], [S['nom'] for S in plan['stations']])
            self.assertEqual([r['role'] for r in proj['radios']], [S['role'] for S in plan['stations']])
            self.assertEqual(proj['systeme']['cle_chiffrement'], plan['systeme']['cle_chiffrement'])


class TestVersion(unittest.TestCase):
    """Version de configuration : classement des modifications et noms des fichiers."""
    def test_classement(self):
        import copy
        p = charger('demo_site_B')
        def mod(f):
            q = copy.deepcopy(p); f(q); return M.classer_modification(p, q)
        self.assertIsNone(mod(lambda q: None))
        # majeures
        self.assertEqual(mod(lambda q: q['radios'].append(dict(q['radios'][1], nom='NOUVELLE', ip_octet=150))), 'majeure')
        self.assertEqual(mod(lambda q: q['radios'].pop(3)), 'majeure')
        self.assertEqual(mod(lambda q: q['radios'].insert(2, q['radios'].pop(4))), 'majeure')     # déplacement
        self.assertEqual(mod(lambda q: q['radios'][1]['peripheriques'].pop()), 'majeure')
        self.assertEqual(mod(lambda q: q['radios'][4]['peripheriques'].append({'type': 'SIRENE', 'nom': 'S', 'do': 8})), 'majeure')
        self.assertEqual(mod(lambda q: q['radios'][2].update(mainv={'actif': True, 'di': 8})), 'majeure')
        # mineures
        self.assertEqual(mod(lambda q: q['radios'][2].update(ip_octet=180)), 'mineure')
        self.assertEqual(mod(lambda q: q['radios'][2].update(puissance_dbm=30)), 'mineure')
        self.assertEqual(mod(lambda q: q['radios'][2].update(nom='RENOMMEE')), 'mineure')
        self.assertEqual(mod(lambda q: q['systeme'].update(description='autre')), 'mineure')
        def pin(q):
            per = next(x for x in q['radios'][1]['peripheriques'] if x.get('di'))
            per['di'] = [8]
        self.assertEqual(mod(pin), 'majeure')        # v1.9 : entrée déplacée sur une remote -> les 150nn se décalent
        def sortie(q):
            per = next(x for x in q['radios'][3]['peripheriques'] if x['type'] == 'SIRENE')
            per['do'] = 5
        self.assertEqual(mod(sortie), 'mineure')       # sortie physique changée : aucun registre ne bouge
        self.assertEqual(mod(lambda q: q['radios'][0].update(mainv={'actif': True, 'di': 7})), 'mineure')   # autre entrée MAINV
        # la version et l'historique ne comptent pas comme des modifications
        self.assertIsNone(mod(lambda q: q.update(version_config='9.9', derniere_generation={})))

    def test_increment(self):
        self.assertEqual(M.prochaine_version('2.3', 'majeure'), '3.0')
        self.assertEqual(M.prochaine_version('2.3', 'mineure'), '2.4')
        self.assertEqual(M.prochaine_version('2.9', 'mineure'), '2.10')
        self.assertEqual(M.prochaine_version('2.3', None), '2.3')
        p = charger('demo_site_A')
        p1, n1 = M.preparer_generation(p)                 # 1re génération : 1.0
        self.assertEqual((M.version_config(p1), n1), ('1.0', None))
        p2, n2 = M.preparer_generation(p1)                # sans modification : inchangée
        self.assertEqual((M.version_config(p2), n2), ('1.0', None))
        p2['radios'][2]['ip_octet'] = 190
        p3, n3 = M.preparer_generation(p2)
        self.assertEqual((M.version_config(p3), n3), ('1.1', 'mineure'))
        p3['radios'][1]['peripheriques'].pop()
        p4, n4 = M.preparer_generation(p3)
        self.assertEqual((M.version_config(p4), n4), ('2.0', 'majeure'))
        self.assertNotIn('version_config', p4['derniere_generation'])

    def test_noms_fichiers(self):
        p = charger('demo_site_B'); p['version_config'] = '3.2'
        with tempfile.TemporaryDirectory() as d:
            plan, f = M.generer_tout(p, d)
            self.assertEqual(sorted(os.path.basename(x) for x in f),
                             ['Demo_Site_B_V3.2.cdb'] + sorted(f'Demo_Site_B_V3.2_{S["nom"]}.xml' for S in plan['stations'])
                             + ['IOPlus_B-BASE_V3.2_DESACTIVE.sconf', 'IOPlus_B-SM3_V3.2_DESACTIVE.sconf'])
        self.assertEqual(M.base_nom_fichier(plan), 'Demo_Site_B_V3.2')
        p['version_config'] = '3'
        self.assertTrue(any('Version de configuration' in e for e in M.valider(p)))



class TestRegistres(unittest.TestCase):
    def test_pas_de_registres_echec(self):
        """Les registres d'échec (152xx–157xx, 15501) ne figurent pas dans la liste des registres."""
        for nom in ('demo_site_A', 'demo_site_B'):
            plan = M.calculer_plan(charger(nom))
            adr = [r['adresse'] for r in plan['registres']]
            self.assertFalse([a for a in adr if 15200 <= a <= 15799], nom)
            self.assertTrue(any(15101 <= a <= 15117 for a in adr))            # les comflags restent
            B = plan['stations'][0]
            self.assertTrue(all(m['fail'] for m in B['reads']))                # toujours utilisés par les mappings


class TestNomsEtRadar(unittest.TestCase):
    def test_noms_16_caracteres(self):
        """Noms de registres et de tags : 15 caractères max (au-delà la radio affiche DIn1, DOut5…), uniques."""
        p = charger('demo_site_B')
        p['radios'][0]['nom'] = 'NOM-TRES-LONG-BASE'                       # 18 caractères
        for r in p['radios'][1:]:
            if r.get('amont') == 'B-BASE': r['amont'] = 'NOM-TRES-LONG-BASE'
        plan = M.calculer_plan(p)
        noms = [r['nom'] for r in plan['registres']]
        self.assertTrue(all(len(n) <= M.NOM_MAX for n in noms), [n for n in noms if len(n) > M.NOM_MAX])
        self.assertEqual(len(noms), len(set(noms)))
        for S in plan['stations']:
            self.assertTrue(all(len(t['nom']) <= M.NOM_MAX for t in S['tags']))
            self.assertTrue(all(len(n) <= M.NOM_MAX for _a, n in S['noms_registres']))
        self.assertEqual(M.nom_court('SB-CA-SM1', 'RADAR_LVL'), 'SB-CA_RADAR_LVL')

    def test_radar_echelle(self):
        """Radar avec échelle : tableau de bord dans l'unité (cm), seuil converti ; sans échelle : mA."""
        p = charger('demo_site_B')
        rad = next(x for r in p['radios'] for x in r['peripheriques'] if x['type'] == 'RADAR')
        plan = M.calculer_plan(p)
        t = next(t for t in plan['stations'][0]['tags'] if t['registre'] == 35201)
        self.assertEqual(t['unites'], 'mA')
        rad.update(mesure_4ma=0, mesure_20ma=1000, unite='cm', seuil_haut_ma=12.0)
        self.assertEqual(M.valider(p), [])
        plan = M.calculer_plan(p)
        t = next(t for t in plan['stations'][0]['tags'] if t['registre'] == 35201)
        self.assertEqual((t['unites'], t['dp1'], t['dp2'], t['haut']), ('cm', '0', '1000', 500.0))
        self.assertIn('= 1000 cm', next(r for r in plan['registres'] if r['adresse'] == 35201)['description'])
        R = plan['stations'][-1]['radars'][0]
        self.assertAlmostEqual(M.unite_vers_ma(M.ma_vers_unite(9.3, R), R), 9.3)
        rad['mesure_20ma'] = 0
        self.assertTrue(any('différentes' in e for e in M.valider(p)))
        rad.pop('mesure_20ma')
        self.assertTrue(any('incomplète' in e for e in M.valider(p)))


class TestDashboardBase(unittest.TestCase):
    def test_contenu(self):
        """Base : toutes les alarmes, une commande de chaque genre, tous les BATTV/MAINV/RSSI/comflags."""
        plan = M.calculer_plan(charger('demo_site_A')); B = plan['stations'][0]
        regs = [t['registre'] for t in B['tags']]
        det = [d['adresse'] for X in plan['stations'] for d in X['detections'] if d['label']]
        self.assertTrue(set(det) <= set(regs))
        genres = [c['genre'] for X in plan['stations'] for c in X['commandes']]
        cmd = [r for r in regs if 401 <= r <= 450]
        self.assertEqual(len(cmd), len(set(genres)))                            # une par genre
        self.assertEqual(sorted(r for r in regs if 30500 < r < 30600), [int(f"305{X['xx']}") for X in plan['stations']])
        self.assertEqual(len([r for r in regs if 15100 < r < 15200]), len(plan['stations']) - 1)
        self.assertEqual(len([r for r in regs if 35100 < r < 35200]), len(plan['stations']) - 1)
        self.assertEqual(plan['avertissements'], [])
        self.assertEqual(sum(n for _g, n in B['groupes']), len(B['tags']))

    def test_limite_50(self):
        """Plus de 50 tags : les RSSI sont retirés et un avertissement est émis."""
        p = charger('demo_site_B')
        modele = p['radios'][1]
        for i in range(8):                                                     # 17 radios au total
            p['radios'].append(dict(json.loads(json.dumps(modele)), nom=f'X{i}', ip_octet=130 + i))
        plan = M.calculer_plan(p); B = plan['stations'][0]
        self.assertLessEqual(len(B['tags']), M.MAX_TAGS)
        self.assertFalse(any(t['unites'] == 'dBm' for t in B['tags']))
        self.assertTrue(plan['avertissements'])
        self.assertEqual(sum(n for _g, n in B['groupes']), len(B['tags']))


class TestFeu(unittest.TestCase):
    """Feu à 4 sorties : rouge, orange clignotant, orange fixe, vert."""
    def test_registres_4_sorties(self):
        plan = M.calculer_plan(charger('demo_site_B'))
        F3 = next(S for S in plan['stations'] if S['nom'] == 'B-F3')
        self.assertEqual([(c['adresse'], c['do']) for c in F3['commandes']],
                         [(403, [1]), (413, [2]), (423, [3]), (443, [4])])
        autres = sorted(r['adresse'] for r in plan['registres'] if r['type'] == 'Commande signalisation')
        self.assertEqual(autres, list(range(431, 438)))                       # autres signalisations : 431-440 (vert : 441-450)
        self.assertEqual(plan['stations'][0]['failsafe'][0], (401, 50))       # fail-safe 401-450

    def test_ancien_format(self):
        """Ancien fichier (do_orange) : lu comme orange clignotant, plan identique."""
        p = charger('demo_site_A'); anc = json.loads(json.dumps(p))
        for r in anc['radios']:
            for x in r['peripheriques']:
                if x['type'] == 'FEU':
                    x['do_orange'] = x.pop('do_orange_cli'); x.pop('do_orange_fixe')
        self.assertEqual(resume(M.calculer_plan(anc)), resume(M.calculer_plan(p)))
        self.assertIsNone(M.classer_modification(anc, p))                     # pas une modification
        q = M.normaliser_projet(anc)
        f = next(x for r in q['radios'] for x in r['peripheriques'] if x['type'] == 'FEU')
        self.assertNotIn('do_orange', f); self.assertEqual(f['do_orange_cli'], 2); self.assertIsNone(f['do_orange_fixe'])

    def test_validation_feu(self):
        def feu(**do):
            p = charger('demo_site_A'); f = next(x for x in p['radios'][4]['peripheriques'] if x['type'] == 'FEU')
            f.update(do_rouge=1, do_orange_cli=None, do_orange_fixe=None, do_vert=None); f.update(do)
            return [e for e in M.valider(p) if 'feu' in e]
        self.assertEqual(feu(do_orange_cli=2), [])
        self.assertEqual(feu(do_orange_fixe=2), [])                            # orange fixe seul : accepté
        self.assertEqual(feu(do_orange_cli=2, do_orange_fixe=4, do_vert=5), [])
        self.assertTrue(feu())                                                 # aucun orange : refusé
        self.assertTrue(feu(do_rouge=None, do_orange_cli=2))                   # pas de rouge : refusé

    def test_base_tous_peripheriques(self):
        """La base accepte tous les périphériques, radar compris (copie locale, sans IO Plus)."""
        p = charger('demo_site_B')
        p['radios'][0]['peripheriques'].append({'type': 'RADAR', 'nom': 'RADAR_B', 'ai': 1, 'seuil_haut_ma': 12.0})
        self.assertEqual(M.valider(p), [])
        plan = M.calculer_plan(p); B = plan['stations'][0]
        dftl = next(m for m in B['scatters'] if m['nom'].endswith('-DFTL'))
        self.assertIn((30001, 35201), dftl['paires'])
        self.assertEqual(B['noms_io']['Ain1'], 'RADAR_B')
        self.assertTrue(all(l[4] not in (501, 502) for l in B['iop']))          # pas de bloc radar IO Plus sur la base

    def test_ajout_sortie_feu_mineure(self):
        p = charger('demo_site_A'); q = json.loads(json.dumps(p))
        next(x for x in q['radios'][4]['peripheriques'] if x['type'] == 'FEU')['do_vert'] = 6
        self.assertEqual(M.classer_modification(p, q), 'mineure')



class TestRelecture(unittest.TestCase):
    """v1.9 : corrections issues de la relecture du code."""

    def projet(self):
        with open(os.path.join(EX, 'demo_site_A.json'), encoding='utf-8') as f:
            return M.normaliser_projet(json.load(f))

    def test_antislash_dans_les_textes(self):
        p = self.projet()
        p['systeme'].update(description='Armoire A\\B', proprietaire='C:\\new', cle_chiffrement='Abc\\1def23#x0123456789ab')
        self.assertEqual(M.valider(p), [])
        with tempfile.TemporaryDirectory() as d:
            ch = os.path.join(d, 't.cdb')
            M.ecrire_cdb(M.calculer_plan(p), ch)
            relu, _ = M.importer_cdb(ch)
        self.assertEqual(relu['systeme']['proprietaire'], 'C:\\new')
        self.assertEqual(relu['systeme']['cle_chiffrement'], 'Abc\\1def23#x0123456789ab')
        self.assertIn('Armoire A\\B', [r.get('description') for r in relu['radios']] + [relu['systeme'].get('description')])

    def test_maximum_100_detections(self):
        p = self.projet()
        base = p['radios'][0]
        base['peripheriques'] = [x for x in base['peripheriques'] if x['type'] not in M.TYPES_ENTREE]
        rem = [dict(nom=f'X-{i:02d}', role='remote', amont=base['nom'], ip_octet=130 + i, mainv={'actif': False},
                    peripheriques=[{'type': 'CABLE', 'nom': 'CABLE', 'di': [1]},
                                   {'type': 'LIDAR6', 'nom': 'LIDAR', 'di': [2, 3, 4, 5, 6, 7]}]) for i in range(16)]
        p['radios'] = [base] + rem                      # 16 x 7 = 112 détections
        self.assertEqual(M.nombre_detections(p['radios']), 112)
        self.assertTrue(any('maximum 100' in e for e in M.valider(p)))
        p['radios'] = [base] + rem[:14]                 # 98 détections
        self.assertFalse(any('maximum 100' in e for e in M.valider(p)))
        # cohérence avec calculer_plan
        q = self.projet()
        pl = M.calculer_plan(q)
        self.assertEqual(M.nombre_detections(q['radios']),
                         sum(1 for r in pl['registres'] if 15001 <= r['adresse'] <= 15100))

    def test_entree_deplacee_sur_remote_majeure(self):
        a = self.projet()
        b = json.loads(json.dumps(a))
        [r for r in b['radios'] if r['nom'] == 'A-SM1'][0]['peripheriques'][0]['di'] = [7]   # CABLE1 : DI1 -> DI7
        self.assertEqual(M.classer_modification(a, b), 'majeure')
        c = json.loads(json.dumps(a))
        c['systeme']['description'] = 'Autre texte'
        self.assertEqual(M.classer_modification(a, c), 'mineure')
        e = json.loads(json.dumps(a))                   # deux câbles d'une remote échangent leurs entrées
        sm = [r for r in e['radios'] if r['nom'] == 'A-SM1'][0]
        sm['peripheriques'][0]['di'], sm['peripheriques'][1]['di'] = [2], [1]
        self.assertEqual(M.classer_modification(a, e), 'majeure')       # 15001 désigne un autre câble
        f = json.loads(json.dumps(a))                   # renommer un périphérique : mineure
        [r for r in f['radios'] if r['nom'] == 'A-SM1'][0]['peripheriques'][0]['nom'] = 'CABLE_X'
        self.assertEqual(M.classer_modification(a, f), 'mineure')
        d = json.loads(json.dumps(a))
        d['radios'][2]['nom'] = 'RENOMMEE'
        self.assertEqual(M.classer_modification(a, d), 'mineure')       # renommer ne décale rien

    def test_pdf_nom_avec_balise(self):
        import views as V, export_pdf as PDF
        p = self.projet()
        p['systeme']['nom_projet'] = 'Site <A> & Co'
        pl = M.calculer_plan(p)
        with tempfile.TemporaryDirectory() as d:
            ch = os.path.join(d, 't.pdf')
            PDF.ecrire_pdf(V.donnees_pdf(pl), ch, pl['systeme']['nom_projet'])
            self.assertGreater(os.path.getsize(ch), 1000)


class TestAnalogique(unittest.TestCase):
    """v2.0 : entrée analogique générique (mesure) et sortie analogique générique (consigne AO)."""

    def projet(self):
        p = M.normaliser_projet(charger('demo_site_A'))
        R = {r['nom']: r for r in p['radios']}
        R['A-BASE']['peripheriques'] += [
            {'type': 'ENTREE_ANA', 'nom': 'BATT_CAM', 'ai': 2, 'mode': 'tension', 'mesure_bas': 0, 'mesure_haut': 20, 'unite': 'V'},
            {'type': 'SORTIE_ANA', 'nom': 'CONS_B', 'ao': 2}]
        R['A-SM1']['peripheriques'] += [
            {'type': 'ENTREE_ANA', 'nom': 'NIVEAU', 'ai': 1, 'mesure_bas': 0, 'mesure_haut': 300, 'unite': 'cm'},
            {'type': 'ENTREE_ANA', 'nom': 'TEMP', 'ai': 2, 'mesure_bas': -20, 'mesure_haut': 60, 'unite': 'degC'},
            {'type': 'ENTREE_ANA', 'nom': 'PLUIE', 'ai': 4, 'mode': 'tension'}]
        R['A-F1']['peripheriques'].append({'type': 'SORTIE_ANA', 'nom': 'VANNE', 'ao': 1, 'mesure_bas': 0,
                                           'mesure_haut': 100, 'unite': '%'})
        return p

    def test_plan(self):
        p = self.projet()
        self.assertEqual(M.valider(p), [])
        pl = M.calculer_plan(p)
        S = {X['nom']: X for X in pl['stations']}
        B, SM1, F1 = S['A-BASE'], S['A-SM1'], S['A-F1']
        reg = {r['adresse']: r for r in pl['registres']}
        self.assertEqual([A['adresse'] for A in B['ana'] + SM1['ana']], [35301, 35302, 35303, 35304])
        self.assertEqual([A['distant'] for A in SM1['ana']], [30001, 30002, 30012])     # AI4 0-5 V = 30012 (v2.4)
        self.assertEqual(reg[35302]['type'], 'Mesure analogique')
        self.assertEqual([c['adresse'] for c in B['consignes'] + F1['consignes']], [45001, 45002])
        # lectures : AI1+AI2 en une lecture, AI4 tension en une autre ; échec 158xx
        lus = [m for m in B['reads'] if m['nom'].startswith('A-SM1_ReadANA')]
        self.assertEqual([(m['distant'], m['nb'], m['local'], m['fail']) for m in lus],
                         [(30001, 2, 35302, 15802), (30012, 1, 35304, 15802)])
        self.assertIn((15801, M.FAILSAFE_COUNT), B['failsafe'])
        # IO Plus : comflag = toutes les lectures en échec, y compris les deux lectures ANA (même registre 158xx)
        bl, cur = [], []
        for l in B['iop']:
            cur.append(l)
            if l[0] == M.OP['STOR']: bl.append(cur); cur = []
        b = next(x for x in bl if x[-1][4] == 15102)
        self.assertIn(15802, [l[4] for l in b if l[0] == M.OP['ADD']])
        # consignes : remote F1 dans son SGNL, base en local ; mesure de la base copiée en local
        sg = next(m for m in B['scatters'] if m['nom'] == 'A-F1-SGNL')
        self.assertIn((45002, 40001), sg['paires'])
        loc = next(m for m in B['scatters'] if m['nom'] == 'A-BASE-SGNL')
        self.assertIn((45001, 40002), loc['paires'])
        dftl = next(m for m in B['scatters'] if m['nom'] == 'A-BASE-DFTL')
        self.assertIn((30010, 35301), dftl['paires'])
        # tableaux de bord et noms d'E/S
        self.assertIn('Mesures', dict(B['groupes'])); self.assertIn('Consignes AO', dict(B['groupes']))
        t = next(t for t in B['tags'] if t['registre'] == 35302)
        self.assertEqual((t['unites'], t['rp1'], t['rp2'], t['dp1'], t['dp2']), ('cm', 16384, 49152, '0', '300'))
        self.assertEqual(SM1['noms_io']['Ain8'], 'PLUIE')        # AI4 en tension = Ain8 dans CConfig (v2.4)
        self.assertEqual(B['noms_io']['Ain6'], 'BATT_CAM')       # AI2 en tension = Ain6
        self.assertEqual(F1['noms_io']['Aot1'], 'VANNE')
        self.assertIn('Mesures', dict(SM1['groupes'])); self.assertIn('Consignes AO', dict(F1['groupes']))

    def test_fichiers_et_polling(self):
        p = self.projet()
        with tempfile.TemporaryDirectory() as d:
            plan, fichiers = M.generer_tout(p, d)
            txt = Path(fichiers[0]).read_bytes().decode('utf-16')
        self.assertIn('VANNE', txt); self.assertIn('BATT_CAM', txt)
        B = plan['stations'][0]
        per = [m for m in B['reads'] + B['scatters'] if m['periode']]
        self.assertEqual(sorted(m['offset'] for m in per), list(range(0, plan['T'], M.CRENEAU_S)))
        fs = [(a, a + c - 1) for a, c in B['failsafe']]
        for m in B['reads'] + B['scatters']:
            if m['fail']: self.assertTrue(any(a <= m['fail'] <= b for a, b in fs), m['nom'])

    def test_validation(self):
        def err(per, radio='A-SM1'):
            p = M.normaliser_projet(charger('demo_site_A'))
            next(r for r in p['radios'] if r['nom'] == radio)['peripheriques'].append(per)
            return ' '.join(M.valider(p))
        self.assertEqual(err({'type': 'ENTREE_ANA', 'nom': 'X', 'ai': 1, 'mode': 'tension'}), '')   # v2.4 : AI1/AI2 0-20 V
        self.assertIn('entrée AI1 à AI4', err({'type': 'ENTREE_ANA', 'nom': 'X', 'ai': 5, 'mode': 'tension'}))
        self.assertIn('AO1 ou AO2', err({'type': 'SORTIE_ANA', 'nom': 'X', 'ao': 3}))
        self.assertIn('échelle incomplète', err({'type': 'ENTREE_ANA', 'nom': 'X', 'ai': 1, 'mesure_bas': 0}))
        self.assertIn('unité', err({'type': 'ENTREE_ANA', 'nom': 'X', 'ai': 1, 'mesure_bas': 0, 'mesure_haut': 5, 'unite': ''}))
        p = self.projet()                                   # AI1 de A-SM1 déjà prise par NIVEAU
        next(r for r in p['radios'] if r['nom'] == 'A-SM1')['peripheriques'].append(
            {'type': 'RADAR', 'nom': 'R', 'ai': 1, 'seuil_haut_ma': 12.0})
        self.assertIn('AI1 déjà utilisée', ' '.join(M.valider(p)))
        self.assertEqual(err({'type': 'ENTREE_ANA', 'nom': 'X', 'ai': 3, 'mode': 'tension'}), '')

    def test_versions(self):
        a = M.normaliser_projet(charger('demo_site_A'))
        b = self.projet()
        self.assertEqual(M.classer_modification(a, b), 'majeure')           # périphériques ajoutés
        c = json.loads(json.dumps(b))
        next(x for r in c['radios'] for x in r['peripheriques'] if x['nom'] == 'NIVEAU')['mesure_haut'] = 400
        self.assertEqual(M.classer_modification(b, c), 'mineure')           # échelle changée : aucun registre ne bouge


class TestXmlRadio(unittest.TestCase):
    """XML E2Config de chaque radio (moteur v2.1)."""

    @staticmethod
    def plat(txt):
        import xml.etree.ElementTree as ET
        r = ET.fromstring(txt.encode('utf-8')); I, T = {}, {}

        def rec(e, p):
            for c in e:
                q = p + '/' + (c.get('name') or c.tag)
                if c.tag == 'item': I[q] = c.find('val').text or ''
                elif c.tag == 'table': T[q] = [[v.text or '' for v in tr] for tr in c]
                else: rec(c, q)
        rec(r, ''); return I, T

    def test_gabarit_sans_donnees_de_site(self):
        I, T = self.plat(Path(ICI, '..', 'resources', 'radio_template.xml').read_text(encoding='utf-8'))
        for k in ('DeviceName', 'Owner', 'Contact', 'Description', 'Location', 'CfgVersion'):
            self.assertEqual(I[f'/identification/{k}'], '', k)
        for k in ('WPA/Passphrase', 'SystemName', 'UpstreamDeviceName'):
            self.assertEqual(I[f'/networking/wifi0/{k}'], '', k)
        for t in ('/DataLog/Records', '/FailSafe/ConfigTable', '/ELPROMesh/ReadMapping', '/ELPROMesh/WriteMapping',
                  '/ELPROMesh/ScatterMapping', '/HMI/Tags', '/Logic/StatementList'):
            self.assertEqual(T[t], [], t)

    def test_contenu_par_station(self):
        for nom in ('demo_site_A', 'demo_site_B'):
            p = charger(nom); plan = M.calculer_plan(p)
            ips = {S['ip'] for S in plan['stations']} | {'127.0.0.1'}
            for S in plan['stations']:
                with self.subTest(nom, station=S['nom']):
                    txt = M.xml_radio(plan, S)
                    self.assertTrue(txt.startswith('<?xml version="1.0" encoding="utf-8"?>\n<group name="E2Config">'))
                    self.assertNotIn('UID', txt)
                    I, T = self.plat(txt)
                    base = S['role'] == 'base'
                    self.assertEqual(I['/identification/DeviceName'], S['nom'])
                    self.assertEqual(I['/networking/wifi0/IP_Address'], S['ip'])
                    self.assertEqual(I['/networking/eth0/IP_Address'], S['ip'])
                    self.assertEqual(I['/networking/wifi0/WPA/Passphrase'], p['systeme']['cle_chiffrement'])
                    self.assertEqual(I['/networking/wifi0/DeviceMode'], str({'base': 0, 'repeater': 1, 'remote': 2}[S['role']]))
                    self.assertEqual(I['/networking/wifi0/UpstreamDeviceName'], S['amont'])
                    self.assertEqual(I['/modbus/Server/Enabled'], '1' if base else '0')
                    self.assertEqual(len(T['/ELPROMesh/ReadMapping']), len(S['reads']))
                    self.assertEqual(len(T['/ELPROMesh/WriteMapping']), len(S['writes']))
                    self.assertEqual(len(T['/ELPROMesh/ScatterMapping']), len(S['scatters']))
                    for l in T['/ELPROMesh/ReadMapping'] + T['/ELPROMesh/WriteMapping'] + T['/ELPROMesh/ScatterMapping']:
                        self.assertIn(l[2], ips)
                    for l in T['/ELPROMesh/ScatterMapping']:
                        self.assertEqual(len(l), 76)
                    self.assertEqual(T['/FailSafe/ConfigTable'], [[str(a), str(c), '0', '1', '0', '0', '0'] for a, c in S['failsafe']])
                    self.assertEqual(len(T['/HMI/Tags']), len(S['tags']))
                    self.assertEqual(T['/IO/IOUsrCfg/IOUsrCfgTable'], [[str(a), n] for a, n in S['noms_registres']])
                    # IO Plus : toujours présent, désactivé par défaut
                    self.assertEqual(I['/Logic/Enabled'], '0')
                    self.assertEqual(T['/Logic/StatementList'], [[str(x) for x in l] for l in (S['iop'] or [])])
                    # datalog : base seulement, liste standard
                    if base:
                        self.assertEqual(T['/DataLog/Records'][:16], [['1', n, str(a), str(c)] for n, a, c in M.LISTE_LOG])
                    else:
                        self.assertNotIn('/DataLog/Records', T)

    def test_option_ioplus(self):
        p = charger('demo_site_B'); plan = M.calculer_plan(p)
        B, R = plan['stations'][0], next(S for S in plan['stations'] if not S['iop'])
        self.assertEqual(self.plat(M.xml_radio(plan, B, True))[0]['/Logic/Enabled'], '1')
        self.assertEqual(self.plat(M.xml_radio(plan, R, True))[0]['/Logic/Enabled'], '0')     # pas de logique : reste à 0
        p['systeme']['ioplus_actif'] = True
        self.assertEqual(M.valider(p), [])
        with tempfile.TemporaryDirectory() as d:
            plan, f = M.generer_tout(p, d)
            sc = [x for x in f if x.endswith('.sconf')]
            self.assertTrue(sc and all(x.endswith('_ACTIVE.sconf') and '_DESACTIVE' not in x for x in sc))
            with tarfile.open(sc[0]) as tf:
                self.assertIn('<item name="Enabled"><val><![CDATA[1]]></val></item>', tf.extractfile('Logic.conf').read().decode())
            xb = next(x for x in f if x.endswith('_B-BASE.xml'))
            self.assertEqual(self.plat(Path(xb).read_text(encoding='utf-8'))[0]['/Logic/Enabled'], '1')
        p['systeme']['ioplus_actif'] = 'oui'
        self.assertTrue(any('IO Plus' in e for e in M.valider(p)))
        p['systeme']['ioplus_actif'] = False
        self.assertEqual(M.classer_modification(dict(p, systeme=dict(p['systeme'], ioplus_actif=True)), p), 'mineure')
        q = dict(p, systeme={k: v for k, v in p['systeme'].items() if k != 'ioplus_actif'})
        self.assertIsNone(M.classer_modification(q, p))          # false = absent : aucune modification

    def test_base_et_log_analogique(self):
        p = charger('demo_site_A')
        R = {r['nom']: r for r in p['radios']}
        R['A-SM1']['peripheriques'].append({'type': 'ENTREE_ANA', 'nom': 'AI2', 'ai': 2})
        plan = M.calculer_plan(p); B = plan['stations'][0]
        I, T = self.plat(M.xml_radio(plan, B))
        batt = next(l for l in T['/IO/AIn'] if l[0] == 'Battery Voltage')
        self.assertEqual((batt[5], batt[7]), ('14.6', '1'))
        self.assertEqual((I['/serial/ttyS0/DataRate'], I['/serial/ttyS1/DataRate']), ('11', '9'))
        noms = [l[1] for l in T['/DataLog/Records']]
        self.assertEqual(noms[16:], ['ANA', 'ANA_FAIL'])
        self.assertIn(['1', 'ANA', '35301', '1'], T['/DataLog/Records'])

    def test_cdata_interdit(self):
        p = charger('demo_site_A'); p['systeme']['proprietaire'] = 'A]]>B'
        self.assertTrue(any(']]>' in e for e in M.valider(p)))
        p['systeme']['proprietaire'] = 'ok'
        plan = M.calculer_plan(p); plan['systeme']['proprietaire'] = 'A]]>B'     # garde-fou de l'écriture
        with self.assertRaises(ValueError):
            M.xml_radio(plan, plan['stations'][0])


class TestReglagesAI(unittest.TestCase):
    """Étalonnage et seuils radio d'une entrée analogique (moteur v2.3)."""

    def projet(self, **reg):
        p = charger('demo_site_A')
        b = next(r for r in p['radios'] if r['role'] == 'base')
        b['peripheriques'].append(dict({'type': 'ENTREE_ANA', 'nom': 'BATT_CAM', 'ai': 4, 'mode': 'tension',
                                        'etalonnage': {'reg_bas': 8192, 'reg_haut': 30720, 'eng_bas': 0, 'eng_haut': 25},
                                        'alarme_radio': {'bas': 11.4, 'haut': 14.6, 'fenetre': 0}}, **reg))
        return p

    def test_plan_cdb_xml(self):
        p = self.projet(); self.assertEqual(M.valider(p), [])
        plan = M.calculer_plan(p); B = plan['stations'][0]; A = B['ana'][0]
        self.assertEqual((A['adresse'], A['distant'], A['io']), (35301, 30012, 'Ain8'))   # AI4 0-5 V (v2.4)
        self.assertIn((30012, 'BATT_CAM'), B['noms_registres'])
        self.assertEqual(A['reglages'], {'Zero': '8192', 'Span': '901.12', 'RegLow': 8192, 'RegHigh': 30720, 'EngLow': '0',
                                         'EngHigh': '25', 'SPLow': '11.4', 'SPHigh': '14.6', 'SPWindow': 0})
        reg = next(r for r in plan['registres'] if r['adresse'] == 35301)
        self.assertIn('8192 = 0 V, 30720 = 25 V', reg['description'])
        t = next(t for t in B['tags'] if t['registre'] == 35301)
        self.assertEqual((t['rp1'], t['rp2'], t['dp1'], t['dp2'], t['haut'], t['bas']), (8192, 30720, '0', '25', '14.6', '11.4'))
        with tempfile.TemporaryDirectory() as d:
            c = M.ecrire_cdb(plan, os.path.join(d, 'x.cdb'))
            txt = Path(c).read_text(encoding='utf-16')
        u = txt[txt.find('name="A-BASE"'):]; io = u[u.find('<IO ID="Ain8">'):]; io = io[:io.find('</IO>')]
        for champ, val in (('Name', 'BATT_CAM'), ('Zero', '8192'), ('Span', '901.12'), ('RegHigh', '30720'),
                           ('EngHigh', '25'), ('SPLow', '11.4'), ('SPHigh', '14.6'), ('SPWindow', '0')):
            self.assertRegex(io, rf'<{champ}(?: d="C")?>{re.escape(val)}</{champ}>', champ)
        I, Tb = TestXmlRadio.plat(M.xml_radio(plan, B))
        self.assertEqual(Tb['/IO/AIn'][11], ['BATT_CAM', '8192', '901.12', '5', '11.4', '14.6', '0', '0'])

    def test_sans_reglages_inchange(self):
        p = self.projet(); b = p['radios'][0]['peripheriques'][-1]
        del b['etalonnage'], b['alarme_radio']
        plan = M.calculer_plan(p)
        self.assertEqual(plan['stations'][0]['ana'][0]['reglages'], {})
        I, Tb = TestXmlRadio.plat(M.xml_radio(plan, plan['stations'][0]))
        self.assertEqual(Tb['/IO/AIn'][11], ['BATT_CAM', '8192', '8192', '5', '0', '0', '0', '0'])

    def test_validation(self):
        mauvais = [{'etalonnage': {'reg_bas': 30720, 'reg_haut': 8192, 'eng_bas': 0, 'eng_haut': 25}},
                   {'etalonnage': {'reg_bas': 8192, 'reg_haut': 30720, 'eng_bas': 5, 'eng_haut': 5}},
                   {'etalonnage': {'reg_bas': 8192.5, 'reg_haut': 30720, 'eng_bas': 0, 'eng_haut': 25}},
                   {'mesure_bas': 0, 'mesure_haut': 10},
                   {'alarme_radio': {'bas': 15, 'haut': 11}},
                   {'alarme_radio': {'bas': 11, 'haut': 15, 'fenetre': 2}}]
        for m in mauvais:
            with self.subTest(m):
                self.assertTrue(M.valider(self.projet(**m)), m)
        q = self.projet(); a = charger('demo_site_A')
        self.assertEqual(M.classer_modification(a, q), 'majeure')
        r = json.loads(json.dumps(q)); r['radios'][0]['peripheriques'][-1]['alarme_radio']['haut'] = 15
        self.assertEqual(M.classer_modification(q, r), 'mineure')


class TestTensionV24(unittest.TestCase):
    """v2.4 : AI1/AI2 en tension 0-20 V (30009/30010, Ain5/Ain6) avec Span 2048 TOUJOURS ; AI3/AI4 0-5 V (30011/30012)."""

    def test_span_2048_partout(self):
        p = charger('demo_site_A'); plan = M.calculer_plan(p)
        with tempfile.TemporaryDirectory() as d:
            txt = Path(M.ecrire_cdb(plan, os.path.join(d, 'x.cdb'))).read_text(encoding='utf-16')
        for S in plan['stations']:
            u = txt[txt.find(f'name="{S["nom"]}"'):]
            for io, (nom, zero, span) in (('Ain5', ('AI1 (0-20V)', '8192', '2048')), ('Ain6', ('AI2 (0-20V)', '8192', '2048')),
                                          ('Ain7', ('AI3 (0-5V)', '8192', '8192')), ('Ain8', ('AI4 (0-5V)', '8192', '8192'))):
                b = u[u.find(f'<IO ID="{io}">'):]; b = b[:b.find('</IO>')]
                for champ, val in (('Name', nom), ('Zero', zero), ('Span', span)):
                    self.assertRegex(b, rf'<{champ}(?: d="C")?>{re.escape(val)}</{champ}>', (S['nom'], io, champ))
            I, Tb = TestXmlRadio.plat(M.xml_radio(plan, S))
            self.assertEqual([l[:3] for l in Tb['/IO/AIn'][8:12]],
                             [['AI1 (0-20V)', '8192', '2048'], ['AI2 (0-20V)', '8192', '2048'],
                              ['AI3 (0-5V)', '8192', '8192'], ['AI4 (0-5V)', '8192', '8192']])

    def test_entree_tension_ai2(self):
        p = charger('demo_site_A')
        p['radios'][0]['peripheriques'].append({'type': 'ENTREE_ANA', 'nom': 'BATT_CAM', 'ai': 2, 'mode': 'tension',
                                                'alarme_radio': {'bas': 11.4, 'haut': 14.6, 'fenetre': 0}})
        self.assertEqual(M.valider(p), [])
        plan = M.calculer_plan(p); B = plan['stations'][0]; A = B['ana'][0]
        self.assertEqual((A['distant'], A['io'], A['rp1'], A['rp2'], A['dp1'], A['dp2'], A['unite']),
                         (30010, 'Ain6', 8192, 49152, 0, 20, 'V'))
        reg = next(r for r in plan['registres'] if r['adresse'] == 35301)
        self.assertEqual(reg['description'], 'AI2 0-20 V : 8192 = 0 V, 49152 = 20 V')
        I, Tb = TestXmlRadio.plat(M.xml_radio(plan, B))
        self.assertEqual(Tb['/IO/AIn'][9], ['BATT_CAM', '8192', '2048', '5', '11.4', '14.6', '0', '0'])
        self.assertIn((30010, 'BATT_CAM'), B['noms_registres'])
        self.assertNotIn((30010, 'AI2 (0-20V)'), B['noms_registres'])
        # pas d'étalonnage sur AI1/AI2 (Span fixe 2048)
        p['radios'][0]['peripheriques'][-1]['etalonnage'] = {'reg_bas': 8192, 'reg_haut': 30720, 'eng_bas': 0, 'eng_haut': 25}
        self.assertTrue(any('Span toujours 2048' in e for e in M.valider(p)))

    def test_migration_format_1(self):
        """Un .elpro.json écrit avant la v2.4 : « AI4 tension » utilisait le registre 30010 = AI2 en tension."""
        ancien = charger('demo_site_A'); ancien['version'] = 1
        ancien['radios'][0]['peripheriques'].append({
            'type': 'ENTREE_ANA', 'nom': 'BATT_CAM', 'ai': 4, 'mode': 'tension', 'unite': 'V',
            'etalonnage': {'reg_bas': 8192, 'reg_haut': 30720, 'eng_bas': 0, 'eng_haut': 25},
            'alarme_radio': {'bas': 11.4, 'haut': 14.6, 'fenetre': 0}})
        ancien['derniere_generation'] = {'systeme': ancien['systeme'], 'radios': json.loads(json.dumps(ancien['radios']))}
        n = M.normaliser_projet(json.loads(json.dumps(ancien)))
        per = n['radios'][0]['peripheriques'][-1]
        self.assertEqual((n['version'], per['ai'], 'etalonnage' in per, per['alarme_radio']['haut']), (2, 2, False, 14.6))
        self.assertEqual(M.calculer_plan(ancien)['stations'][0]['ana'][0]['distant'], 30010)     # même registre qu'avant
        p2, niveau = M.preparer_generation(ancien)
        self.assertEqual(niveau, 'mineure')                     # fichiers de la radio changés (Span 2048)
        p3, niveau = M.preparer_generation(p2)
        self.assertIsNone(niveau)                               # ensuite : plus aucune différence
        self.assertEqual(M.normaliser_projet(json.loads(json.dumps(p2)))['radios'][0]['peripheriques'][-1]['ai'], 2)


class TestRedemarrageAuto(unittest.TestCase):
    """Redémarrage automatique des radios, Fail Safe Reboot (moteur v2.5)."""
    plat = staticmethod(TestXmlRadio.plat)

    def plan(self, actif=True, nom='demo_site_B'):
        p = charger(nom)
        if actif:
            p['systeme']['redemarrage_auto'] = True
        return p, M.calculer_plan(p)

    def test_desactive_par_defaut(self):
        p, plan = self.plan(False)
        self.assertFalse(M.redemarrage_auto(p))
        for S in plan['stations']:
            I, _T = self.plat(M.xml_radio(plan, S))
            self.assertFalse([k for k in I if 'Reboot' in k], S['nom'])
            self.assertFalse(any(m.get('force') for m in S['scatters']))
            self.assertNotIn(M.REBOOT_REG, [a for a, _c in S['failsafe']])

    def test_remotes(self):
        p, plan = self.plan()
        B, rem = plan['stations'][0], plan['stations'][1:]
        for S in rem:
            xx = S['xx']
            lk = [m for m in S['reads'] if m['nom'] == f"{S['nom']}_LINKCHK"]
            self.assertEqual(lk, [dict(nom=f"{S['nom']}_LINKCHK", dest='UID1', local=31900, distant=30007, nb=1, fail=15900,
                                       inv=0, periode=600, offset=int(xx) * 22, timeout=20)])
            self.assertLess(lk[0]['offset'], 600)
            self.assertIn((15900, 1), S['failsafe'])
            self.assertIn((15900, 'REBOOT_REQ'), S['noms_registres'])
            sg = [m for m in B['scatters'] if m['nom'] == f"{S['nom']}-SGNL"]
            st_ = [m for m in S['writes'] if m['nom'] == 'START']
            if S['commandes'] or S['consignes']:
                self.assertEqual(st_, [dict(nom='START', dest='UID1', local=15900, distant=int(f'159{xx}'), nb=1, inv=1,
                                            cos=1, force=0, ack=1)])
                self.assertEqual(sg[0]['force'], int(f'159{xx}'))
            else:
                self.assertEqual((st_, sg), ([], []))
        self.assertTrue(any(S['commandes'] for S in rem) and any(not S['commandes'] for S in rem))
        self.assertEqual(B['failsafe'][-1], (15900, 18))
        self.assertFalse(B['reads'][0]['nom'].endswith('LINKCHK'))
        # la grille de polling de la base ne change pas
        _p0, plan0 = self.plan(False)
        self.assertEqual((plan['T'], plan['creneaux'], plan['registres']), (plan0['T'], plan0['creneaux'], plan0['registres']))

    def test_ioplus_base(self):
        _p, plan = self.plan()
        B, rem = plan['stations'][0], plan['stations'][1:]
        fails = [int(f'{f}{S["xx"]}') for S in rem for f in range(152, 159)] + [int(f'155{S["xx"]}') for S in rem]
        mem = simuler_iop(B['iop'], {a: 1 for a in fails})
        self.assertEqual(mem[15900], 1)                          # toutes les remotes muettes
        mem = {a: 1 for a in fails}; mem[int(f"152{rem[-1]['xx']}")] = 0; mem[int(f"155{rem[-1]['xx']}")] = 0
        self.assertEqual(simuler_iop(B['iop'], mem)[15900], 0)   # une seule remote répond
        self.assertLessEqual(len(B['iop']), 300)

    def test_xml(self):
        _p, plan = self.plan()
        for S in plan['stations']:
            txt = M.xml_radio(plan, S)
            I, T = self.plat(txt)
            self.assertEqual((I['/FailSafe/RebootEnable'], I['/FailSafe/RebootRegister'], I['/FailSafe/RebootTimeout']),
                             ('1', '15900', '14400'), S['nom'])
            g = txt[txt.index('<group name="FailSafe">'):]
            g = g[:g.index('</group>')]
            self.assertLess(g.index('</table>'), g.index('RebootEnable'))      # après ConfigTable, comme l'export
            self.assertLess(g.index('RebootEnable'), g.index('RebootRegister'))
            self.assertLess(g.index('RebootRegister'), g.index('RebootTimeout'))
            self.assertIn('    <item name="RebootTimeout">\n      <val><![CDATA[14400]]></val>\n    </item>', txt)
            self.assertEqual(T['/FailSafe/ConfigTable'], [[str(a), str(c), '0', '1', '0', '0', '0'] for a, c in S['failsafe']])
            if S['role'] == 'base':
                for m, l in zip(S['scatters'], T['/ELPROMesh/ScatterMapping']):
                    self.assertEqual((l[1], l[10]), (m['nom'], str(m.get('force', 0))))
                self.assertTrue(any(l[10].startswith('159') for l in T['/ELPROMesh/ScatterMapping']))
            else:
                self.assertIn(['1', f"{S['nom']}_LINKCHK", plan['stations'][0]['ip'], '0', '600', str(int(S['xx']) * 22),
                               '20', '0', '15900', '31900', '30007', '1'], T['/ELPROMesh/ReadMapping'])

    def test_cdb_et_vues(self):
        import views as V
        p, plan = self.plan()
        with tempfile.TemporaryDirectory() as d:
            _plan, f = M.generer_tout(p, d)
            cdb = Path(f[0]).read_text(encoding='utf-16')
            self.assertNotIn('Reboot', cdb)                      # absent de CConfig : XML seulement
            self.assertIn('<ForceReg d="C">15904</ForceReg>', cdb)
            self.assertIn('<FailReg d="C">15900</FailReg>', cdb)
            self.assertIn('<Name>B-F2_LINKCHK</Name>', cdb)
        ck = next(s for s in V.donnees_pdf(plan) if s['titre'].startswith('4.'))['blocs'][0]['items']
        self.assertTrue(any('Fail Safe Reboot' in x and '.cdb' in x for x in ck))
        synthese = dict(V.donnees_pdf(plan)[0]['blocs'][0]['contenu'])
        self.assertTrue(synthese['Redémarrage automatique'].startswith('activé'))
        self.assertTrue(any(n['chemin'][-1] == 'Fail Safe Reboot' for n in V.vue_page2(plan)))
        _p0, plan0 = self.plan(False)
        self.assertEqual(dict(V.donnees_pdf(plan0)[0]['blocs'][0]['contenu'])['Redémarrage automatique'], 'désactivé')
        self.assertFalse(any(n['chemin'][-1] == 'Fail Safe Reboot' for n in V.vue_page2(plan0)))

    def test_base_seule(self):
        p = charger('demo_site_A'); p['radios'] = p['radios'][:1]; p['systeme']['redemarrage_auto'] = True
        plan = M.calculer_plan(p)
        I, _T = self.plat(M.xml_radio(plan, plan['stations'][0]))
        self.assertNotIn('/FailSafe/RebootEnable', I)            # rien pour déclencher : rien n'est activé

    def test_option(self):
        p = charger('demo_site_B')
        p['systeme']['redemarrage_auto'] = 'oui'
        self.assertTrue(any('Redémarrage automatique' in e for e in M.valider(p)))
        p['systeme']['redemarrage_auto'] = False
        self.assertEqual(M.valider(p), [])
        self.assertEqual(M.classer_modification(p, dict(p, systeme=dict(p['systeme'], redemarrage_auto=True))), 'mineure')
        q = dict(p, systeme={k: v for k, v in p['systeme'].items() if k != 'redemarrage_auto'})
        self.assertIsNone(M.classer_modification(q, p))          # false = absent : aucune modification


class TestBatterieAI(unittest.TestCase):
    """Batterie lue sur AI1/AI2 0-20 V au lieu de 30007 (moteur v2.6), option par radio « batterie_ai »."""
    plat = staticmethod(TestXmlRadio.plat)

    def plan(self, radios=(0, 1), nom='demo_site_B'):
        p = charger(nom)
        for i in radios:
            p['radios'][i]['batterie_ai'] = 1
        return p, M.calculer_plan(p)

    def test_sans_option_inchange(self):
        p0 = charger('demo_site_B')
        p, plan = self.plan(())
        self.assertEqual(resume(plan), resume(M.calculer_plan(p0)))
        p['radios'][1]['batterie_ai'] = None                   # null = absent
        self.assertEqual(resume(M.calculer_plan(p)), resume(M.calculer_plan(p0)))
        self.assertIsNone(M.classer_modification(p0, p))

    def test_remote(self):
        _p, plan = self.plan()
        B, S, S2 = plan['stations'][0], plan['stations'][1], plan['stations'][2]
        rd = {m['nom']: m for m in B['reads']}
        self.assertEqual((rd[f"{S['nom']}_ReadBATTV"]['distant'], rd[f"{S['nom']}_ReadBATTV"]['local']), (30009, 30502))
        self.assertEqual(rd[f"{S2['nom']}_ReadBATTV"]['distant'], 30007)        # radio sans l'option : inchangée
        self.assertEqual(S['noms_io']['Ain5'], 'BATTV')
        self.assertNotIn('Ain5', S2['noms_io'])
        self.assertIn((30009, 'BATTV'), S['noms_registres'])
        self.assertNotIn((30009, 'AI1 (0-20V)'), S['noms_registres'])
        bat = next(t for t in S['tags'] if t['nom'] == 'Batterie')
        self.assertEqual((bat['registre'], bat['rp1'], bat['rp2'], bat['dp1'], bat['dp2']), (30009, 8192, 49152, 0, 20))
        bat2 = next(t for t in S2['tags'] if t['nom'] == 'Batterie')
        self.assertEqual((bat2['registre'], bat2['dp2']), (30007, 40))
        reg = {r['adresse']: r for r in plan['registres']}
        self.assertEqual(reg[30502]['description'], 'AI1 0-20 V : 8192 = 0 V, 49152 = 20 V')
        self.assertEqual(reg[30503]['description'], '8192 = 0 V, 49152 = 40 V')
        self.assertEqual(reg[30502]['type'], reg[30503]['type'])
        vb = {t['registre']: t for t in B['tags'] if t['nom'].startswith('VBATT')}
        self.assertEqual((vb[30502]['dp2'], vb[30503]['dp2'], vb[30501]['dp2']), (20, 40, 20))
        # 12,4 V lus sur AI1 : (brut - 8192) / 2048 côté campbell et tableau de bord
        brut = 8192 + round(12.4 * 2048)
        t = vb[30502]
        self.assertAlmostEqual(t['dp1'] + (brut - t['rp1']) * (t['dp2'] - t['dp1']) / (t['rp2'] - t['rp1']), 12.4, places=3)

    def test_base(self):
        _p, plan = self.plan((0,))
        B = plan['stations'][0]
        dftl = next(m for m in B['scatters'] if m['nom'].endswith('-DFTL'))
        self.assertIn((30009, 30501), dftl['paires'])
        self.assertNotIn(30007, [a for a, _b in dftl['paires']])
        self.assertEqual(B['sensibilite'], [(30009, 1, 205)])
        self.assertIn((30009, 'BATTV'), B['noms_registres'])
        self.assertNotIn((30007, 'BATTV'), B['noms_registres'])
        self.assertEqual(B['noms_io']['Ain5'], 'BATTV')
        _p0, plan0 = self.plan(())
        self.assertEqual(plan0['stations'][0]['sensibilite'], [(30007, 1, 3276)])
        # grille de polling et numéros de registres inchangés
        self.assertEqual((plan['T'], plan['creneaux'], [r['adresse'] for r in plan['registres']]),
                         (plan0['T'], plan0['creneaux'], [r['adresse'] for r in plan0['registres']]))

    def test_redemarrage_auto_lit_toujours_30007(self):
        p, _plan = self.plan((0,))
        p['systeme']['redemarrage_auto'] = True
        plan = M.calculer_plan(p)
        for S in plan['stations'][1:]:
            lk = next(m for m in S['reads'] if m['nom'].endswith('_LINKCHK'))
            self.assertEqual(lk['distant'], 30007)              # contrôle de liaison : valeur inutilisée, registre toujours présent

    def test_cdb_et_xml(self):
        p, plan = self.plan()
        B, S = plan['stations'][0], plan['stations'][1]
        I, T = self.plat(M.xml_radio(plan, S))
        self.assertEqual(T['/IO/AIn'][8][:3], ['BATTV', '8192', '2048'])
        self.assertIn(['30009', 'BATTV'], T['/IO/IOUsrCfg/IOUsrCfgTable'])
        self.assertIn(['Batterie', '30009', '0', 'V', '16', '9', '14.5', '11.5', '0', '8192', '49152', '0', '20'], T['/HMI/Tags'])
        I, T = self.plat(M.xml_radio(plan, B))
        self.assertEqual(T['/ELPROMesh/Sensitivity'], [['30009', '1', '205']])
        self.assertIn(['1', f"{S['nom']}_ReadBATTV", S['ip'], '0', str(plan['T']), '0', '20', '0', '15202', '30502', '30009', '1'],
                      T['/ELPROMesh/ReadMapping'])
        with tempfile.TemporaryDirectory() as d:
            _plan, f = M.generer_tout(p, d)
            cdb = Path(f[0]).read_text(encoding='utf-16')
        self.assertIn('<Sensitivity d="C">205</Sensitivity>', cdb)
        self.assertIn('<FirstRemoteReg d="C">30009</FirstRemoteReg>', cdb)
        self.assertEqual(len(re.findall(r'<IO ID="Ain5">\s*<Name d="C">BATTV</Name>', cdb)), 2)

    def test_validation(self):
        p = charger('demo_site_B')
        for v in ('AI1', True, 5, 0.5):
            p['radios'][1]['batterie_ai'] = v
            self.assertTrue(any('« Tension batterie » : AI1, AI2 ou borne BAT' in e for e in M.valider(p)), v)
        for v in (3, 4):                                             # 0-5 V : refusées (décision du 02.12.2026)
            p['radios'][1]['batterie_ai'] = v
            self.assertTrue(any(f'batterie sur AI{v} impossible' in e for e in M.valider(p)), v)
        p['radios'][1]['batterie_ai'] = None
        self.assertEqual(M.valider(p), [])
        p = charger('demo_site_B')
        i = next(i for i, r in enumerate(p['radios']) if any(x['type'] == 'RADAR' and x['ai'] == 1 for x in r['peripheriques']))
        p['radios'][i]['batterie_ai'] = 1
        E = M.valider(p)
        self.assertTrue(any('AI1 déjà utilisée par la batterie' in e for e in E), E)
        p = charger('demo_site_B')
        p['radios'][1]['peripheriques'].append({'type': 'ENTREE_ANA', 'nom': 'NIV', 'ai': 1, 'mode': 'courant'})
        p['radios'][1]['batterie_ai'] = 1
        self.assertTrue(any('AI1 déjà utilisée par la batterie' in e for e in M.valider(p)))
        p['radios'][1]['peripheriques'][-1]['ai'] = 2                 # AI2 reste libre
        self.assertEqual(M.valider(p), [])

    def test_version_et_vues(self):
        import views as V
        p0 = charger('demo_site_B')
        p, plan = self.plan((1,))
        self.assertEqual(M.classer_modification(p0, p), 'mineure')       # aucun registre ne change de numéro
        S = plan['stations'][1]
        cab = [l for l in V.donnees_excel(plan)[2]['lignes'] if l[0] == S['nom'] and l[1] == 'AI1']
        self.assertEqual(cab, [[S['nom'], 'AI1', 'BATTV', 'Batterie 0-20 V', 30502, '']])
        ck = next(s for s in V.donnees_pdf(plan) if s['titre'].startswith('4.'))['blocs'][0]['items']
        self.assertEqual([x for x in ck if 'batterie sur AI1' in x],
                         [f"{S['nom']} : batterie sur AI1 → 30009 de la radio = 8192 + 2048 × tension mesurée au voltmètre "
                          f"sur la batterie (± 0,1 V) ; 30502 de la base reprend la même valeur."])

    def test_ai2(self):
        p = charger('demo_site_B')
        p['radios'][0]['batterie_ai'] = 2
        p['radios'][2]['batterie_ai'] = 2
        plan = M.calculer_plan(p)
        B, S = plan['stations'][0], plan['stations'][2]
        rd = {m['nom']: m for m in B['reads']}
        self.assertEqual(rd[f"{S['nom']}_ReadBATTV"]['distant'], 30010)
        self.assertIn((30010, 30501), next(m for m in B['scatters'] if m['nom'].endswith('-DFTL'))['paires'])
        self.assertEqual(B['sensibilite'], [(30010, 1, 205)])
        self.assertEqual((S['noms_io']['Ain6'], B['noms_io']['Ain6']), ('BATTV', 'BATTV'))
        self.assertIn((30010, 'BATTV'), S['noms_registres'])
        self.assertIn((30009, 'AI1 (0-20V)'), S['noms_registres'])               # AI1 garde son nom par défaut
        self.assertEqual({r['adresse']: r['description'] for r in plan['registres']}[30503],
                         'AI2 0-20 V : 8192 = 0 V, 49152 = 20 V')
        _I, T = TestXmlRadio.plat(M.xml_radio(plan, S))
        self.assertEqual(T['/IO/AIn'][9][:3], ['BATTV', '8192', '2048'])
        self.assertEqual(T['/IO/AIn'][8][:3], ['AI1 (0-20V)', '8192', '2048'])
        import views as V
        self.assertIn([S['nom'], 'AI2', 'BATTV', 'Batterie 0-20 V', 30503, ''], V.donnees_excel(plan)[2]['lignes'])


if __name__ == '__main__':
    unittest.main()
