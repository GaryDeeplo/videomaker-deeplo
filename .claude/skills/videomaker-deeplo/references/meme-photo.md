# Mème photo en boucle (`meme.py`)

Une photo forte, deux phrases, 7 à 9 s qui se rejouent sans que la reprise se voie. Aucun rush, aucune voix : c'est le
format le plus rapide du skill (une minute de calcul). Il marche quand la blague se comprend en une lecture.

## Les étapes
1. **La blague d'abord.** Une situation que le public connaît + un double sens tiré de son métier. Deux blocs : la phrase
   normale, puis la chute. 4 lignes au plus, 12 à 18 mots en tout. Propose 3 idées, l'utilisateur choisit. La chute ne
   s'explique pas, elle ne se répète pas dans la légende.
2. **La photo.** Verticale (9:16, au moins 1080 px de large), une scène lisible en une seconde, de la place vide en haut
   pour le texte. Elle vient de l'utilisateur, ou d'un générateur d'images qu'il utilise lui-même (demande-lui le
   fichier) : décris-lui la scène, le cadrage de dos ou en plan large, la lumière, et « grand espace calme en haut ».
3. **L'aperçu**, une seule image :
   ```bash
   python .claude/skills/videomaker-deeplo/scripts/new_job.py "<client>" "<sujet>" --brand <dossier>
   python .claude/skills/videomaker-deeplo/scripts/meme.py <job> <slug> --photo <fichier> --texte "ligne 1 | ligne 2" --texte "chute 1 | chute 2" --apercu
   ```
   Regarde `work/<slug>_meme.jpg` et montre-la. `a_verifier` signale une photo trop petite, un cadrage qui coupe trop ou
   un visage recouvert.
4. **Ce qui bouge** (facultatif) : écris les zones dans `work/<slug>_meme.json`, points en % de la photo d'origine
   (0,0 = en haut à gauche), au moins 3 par zone :
   ```json
   {"effets": [{"type": "pluie", "zone": [[15, 49], [87, 49], [64, 57], [28, 55]], "force": 1}]}
   ```
   | Type | Pour | Effet |
   |---|---|---|
   | `pluie` | une vitre, un pare-brise, un extérieur mouillé | gouttes qui tombent, vitre qui ondule, reflets qui scintillent |
   | `eau` | piscine, mer, lac | ondulation et reflets |
   | `scintille` | lumières de ville, guirlandes, gouttes, étoiles | seuls les points brillants vibrent |
   | `feuillage` | palmiers, arbres, rideaux | balancement lent |
   Une ou deux zones suffisent. Jamais sur une personne, un visage, un texte ni un écran.
5. **La vidéo** : la même commande sans `--apercu` (les réglages sont relus). `renders/<slug>.mp4` + une couverture.
   `boucle.reprise` doit rester proche de `boucle.entre_deux_images` ; sinon `a_verifier` dit « la reprise se voit ».
6. **La légende** : une phrase qui prolonge la blague (la réponse de l'autre personne, la suite de l'histoire), pas une
   explication. Les emojis vont là, pas sur l'image.

## Musique
- `--musique <fichier>` : la durée devient un nombre pair de mesures, au plus près de `--duree` (8 s), pour que le son
  boucle aussi. Le tempo est mesuré (`--bpm` pour l'imposer), le passage est choisi sur un temps fort (`--depart` en
  secondes pour l'imposer), `--ralentir 10` enlève 10 BPM sans changer la hauteur. Niveau final : -14 LUFS.
- Droits : seulement un morceau dont l'utilisateur a la licence, ou la banque `sounds/`. Un titre connu se choisit dans
  l'application au moment de publier : livre alors la vidéo muette (sans `--musique`, ou `--sans-musique`).
- YouTube peut bloquer un Short dont la musique est reconnue : vérifie « Restrictions » dans YouTube Studio avant
  l'heure prévue.

## Réglages
`--position haut|bas` (auto : en haut, sinon en bas si un visage gêne), `--mouvement 0` à `2` (tremblement de main),
`--centre 40,50` (point gardé au milieu quand la photo n'est pas en 9:16), `--taille`, `--duree`,
`--plateforme tous|reels|tiktok|shorts`. Dans le JSON : `police` (fichier), `graisse`.

## Règles
- Une vraie personne n'apparaît que si c'est l'utilisateur ou si elle a donné son accord. Pas de personnalité connue, pas
  de mineur, pas de moquerie sur quelqu'un de reconnaissable.
- Une image générée qui pourrait passer pour une vraie scène se signale à la publication (option « contenu IA » des
  applications).
- On reprend un format, jamais la photo ni la phrase d'un autre compte.
