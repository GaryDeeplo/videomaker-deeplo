# Composants animés « niveau création » (kit)

Temps forts de `work/<slug>_panels.json` (écran partagé, cartes, explainer), posés sur un mot dit comme les autres.
Construits sur `scripts/kit.py` : caméra interne (plan large, rapprochement sur la donnée clé, recul), profondeur
(ombres en 3 couches), curseur scénarisé (arc, survol, clic avec onde), états d'interface, chiffres qui roulent
chiffre par chiffre, reflet au moment fort, données denses à graine fixe (sans texte inventé), courbes de la marque
(`motion.py`). Chorégraphie en 5 actes : établir, peupler, agir, payoff, respirer. Un composant du kit passe avant
l'ancien du même nom ; `"niveau": "propre"` dans le temps fort garde l'ancien. Un temps fort de 3 s ou plus les montre
en entier (resserrés sinon) ; en look cartes floutées, ils gardent 3,2 s avant le retour au visage.
Textes et chiffres : uniquement ceux du JSON (réels, ou annoncés comme exemple).

| Type | Ce qu'on voit | JSON (champs principaux) |
|---|---|---|
| `calendar` | agenda dense, le curseur crée l'événement, les jours suivants s'allument reliés, compteur qui roule | `month`, `year`, `marks`, `title`, `event`, `unit` |
| `timeline` | logiciel de montage : règle, vignettes, forme d'onde ; la lame coupe, les plans se rapprochent, la durée roule | `title`, `tracks`, `label`, `duree`, `brut`, `clips`, `coupes`, `projet` |
| `kanban` | tableau de tâches : le curseur soulève une carte et la dépose dans la colonne suivante, compteurs ±1 | `title`, `board`, `columns` [{`title`, `cards`}], `move` {`from`, `card`, `to`}, `then` |
| `revenue` | montant qui roule, courbe avec aire et point « live », paiements qui plongent dans le total, variation | `title`, `value`, `currency`, `points`, `labels`, `delta`, `payments` |
| `kpi` | tableau de bord : 3 cartes KPI, sparklines, barres, rapprochement sur la barre clé avec annotation | `title`, `period`, `cards` [{`label`, `value`, `delta`, `points`}], `bars` {`labels`, `values`, `highlight`, `note`} |
| `chat` | iPhone : fil de messages, « en train d'écrire », « Lu », réaction | `title`, `time`, `messages` [{`from`: them\|me, `text`}], `reaction`, `key` |
| `notifs` | écran verrouillé : notifications qui s'empilent, « +N », la dernière vient vers la caméra | `plus`, `items` [{`app`, `titre`, `texte`, `heure`}] |
| `island` | Dynamic Island qui se déploie : livraison, minuteur ou paiement reçu | `kind`, `label`, `sub`, `value`, `progress` |
| `form` | navigateur : champs remplis au curseur (focus, frappe, coche), bouton chargement puis succès, récapitulatif | `url`, `title`, `fields` [{`label`, `value`}], `button`, `done` |
| `search` | barre de recherche : suggestions filtrées à chaque lettre, clic, page de résultats | `query`, `url`, `results`, `highlight`, `suggestions` |
| `todo` | liste de tâches : coches en ressort, texte barré, tâche qui glisse en bas, anneau « k/n » | `title`, `items`, `done` |
| `map` | globe qui tourne vers la zone, comètes depuis le pays d'origine, pays qui s'allument, étiquettes | `title`, `countries`, `from`, `zoom`, `label`, `notes`, `unit` |
| `beam` | schéma d'intégrations : outils reliés au centre par des faisceaux, compteur, centre qui pulse | `title`, `center` {`label`, `logo`}, `items` [{`label`, `logo`}], `layout`: orbit\|arc, `unit` |

Détail et exemple complet de chaque JSON : docstrings de `scripts/kit.py`, `kit_montage.py`, `kit_data.py`,
`kit_mobile.py`, `kit_web.py`, `kit_carte.py`. Nouveau composant : une famille `scripts/kit_<famille>.py` avec
`TYPES = {"<type>": fn(b, sid, s0, d, W, ph, u, esc) -> (html, js)}` et `css(W, ph, acc, on_acc)`, sur les primitives
de `kit.py` ; testé (`check` sans erreur, snapshot regardé) en écran partagé et en look cartes.
