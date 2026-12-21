# demarrerWeb.sh — démarre le serveur du modèle de chat (llama-server) et lance l'interface web.
# À lancer depuis le dossier du projet avec : source demarrerWeb.sh
# L'environnement Python est cherché dans ~/venv-rag-v2 ; pour un autre chemin :
#   VENV=~/mon-venv source demarrerWeb.sh
# Le serveur du modèle de chat reste lancé après l'interface ; pour l'arrêter :
#   python3 demarrer_serveurs.py --arreter
source "${VENV:-$HOME/venv-rag-v2}/bin/activate"
set +H
python3 demarrer_serveurs.py --seulement chat || return 1 2>/dev/null || exit 1
free -h
[ "$(free -m | awk '/^(Échange|Swap)/{print $3}')" -gt 500 ] && echo "Attention : échange (swap) utilisé, les traductions seront plus lentes."
python3 interface_web.py
