# Signeurs synthétiques : pourquoi, combien, comment on évalue

## Pourquoi on simule plus de signeurs

Nous n'avions pas accès à des jeux de données de LSF avec plusieurs signeurs, et le temps a manqué pour en enregistrer davantage : nous avons trois vrais signeurs (s01, s02, s03), avec 18 clips pour *bonjour* et *au revoir*, 12 pour *merci* (s01, s02) et 12 pour *ça va* (s02, s03). Avec si peu de personnes, un réseau apprend vite « la façon de signer de ces trois personnes » plutôt que le signe. Nous fabriquons donc des signeurs synthétiques à partir de nos vrais enregistrements, sur les points clés MediaPipe (pas sur les vidéos) : proportions du corps, taille des mains, amplitude et vitesse des gestes, échelle, position, inclinaison, bruit. Le miroir est désactivé, car il peut changer le sens d'un signe.

Ces signeurs ne sont pas des personnes : ils élargissent la variété des corps et des rythmes, pas celle des styles de signation. Ils ne servent **qu'à l'entraînement**, sont marqués comme synthétiques (noms de fichiers, manifeste, `meta-synthese.jsonl`), et le programme refuse de les utiliser dans le test. Le score est toujours mesuré sur de vrais enregistrements d'un signeur que le modèle n'a pas vu.

## Combien : 40 signeurs par clip réel

Mesures exploratoires sur les vrais clips (validation croisée par signeur, 20 époques, top 1 sur 60 vrais clips, un tirage par ligne) :

| Signeurs synthétiques | Top 1 (graine 0) | Top 1 (graine 1) |
|---|---|---|
| 0 | 46,7 % | 53,3 % |
| 10 | 50,0 % | |
| 20 | 51,7 % | |
| 40 | 60,0 % | 55,0 % |
| 80 | 56,7 % | |

Le gain est modeste (de l'ordre de +7 points à 40) et plafonne vers 40 ; l'écart entre deux graines (6 points) est du même ordre que l'effet. Nous retenons 40, au-delà le coût grandit sans bénéfice visible. Nous ne prétendons pas que le synthétique « prouve » un gain : il est cohérent avec une amélioration, rien de plus.

## Découpe du test et ce qu'elle vaut

Découpage retenu : **un vrai signeur mis de côté à tour de rôle** (validation croisée « leave-one-signer-out »). Pour chaque pli, le modèle est entraîné sur les deux autres signeurs (et sur leurs seuls synthétiques), puis testé sur tous les vrais clips du signeur écarté : s01 (18 clips : bonjour, au revoir, merci), s02 (24 clips : les quatre signes), s03 (18 clips : bonjour, au revoir, ça va). Chaque vrai clip est testé une fois, jamais vu à l'entraînement, ni lui ni un synthétique qui en dérive.

Ce que ça vaut :
- C'est le test le plus honnête possible ici : il mesure la généralisation à une personne inconnue.
- Il ne repose que sur **trois** personnes. Les 60 clips d'un même signeur sont très corrélés : l'échantillon réel est proche de 3, pas de 60. L'incertitude est grande (plusieurs points d'écart juste entre deux graines) ; on rapporte le score par signeur, pas seulement la moyenne.
- *merci* et *ça va* n'ont que deux signeurs : quand l'un est écarté, il ne reste qu'un seul vrai signeur pour ce signe. Ces plis sont les plus durs.
- Avec 4 signes, le hasard donne 25 % en top 1 et **75 % en top 3** : le top 3 est quasi sans valeur ici, le top 1 est la mesure à citer.
- Un test « mêmes signeurs, répétitions inédites » (`--test-par-mot`) reste possible mais est plus optimiste (même personne) : à ne pas présenter comme un score sur signeur inconnu.
