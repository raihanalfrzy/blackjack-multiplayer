from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import random
import uuid

app = Flask(__name__)
app.secret_key = 'rahasiabanget2024'

MAX_PLAYERS = 10

# Kartu
SUITS = ['♥', '♦', '♣', '♠']
RANKS = ['2','3','4','5','6','7','8','9','10','J','Q','K','A']
VALUES = {r: i for i, r in enumerate(RANKS, 2)}
VALUES['J'] = VALUES['Q'] = VALUES['K'] = 10
VALUES['A'] = 11

def create_deck():
    deck = [{'rank': r, 'suit': s, 'value': VALUES[r]} for s in SUITS for r in RANKS]
    random.shuffle(deck)
    return deck

def calculate_hand(hand):
    total = sum(c['value'] for c in hand)
    aces = sum(1 for c in hand if c['rank'] == 'A')
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total

# Game state
game_state = {
    'game_started': False,
    'deck': [],
    'players': {},        # player_id -> {hand, score, is_finished, bust}
    'player_sessions': {}, # session_id -> player_id
    'player_names': {},    # player_id -> nama
    'dealer_hand': [],
    'dealer_score': 0,
    'current_player_idx': 0,
    'player_ids': [],
    'game_over': False,
    'result_message': '',
    'dealer_revealed': False
}

def reset_game():
    if not game_state['player_ids']:
        return
    deck = create_deck()
    players = {}
    for pid in game_state['player_ids']:
        players[pid] = {
            'hand': [deck.pop(), deck.pop()],
            'score': 0,
            'is_finished': False,
            'bust': False
        }
    dealer_hand = [deck.pop(), deck.pop()]
    for pid, pdata in players.items():
        pdata['score'] = calculate_hand(pdata['hand'])
        if pdata['score'] == 21:
            pdata['is_finished'] = True

    game_state['game_started'] = True
    game_state['deck'] = deck
    game_state['players'] = players
    game_state['dealer_hand'] = dealer_hand
    game_state['dealer_score'] = calculate_hand(dealer_hand)
    game_state['current_player_idx'] = 0
    game_state['game_over'] = False
    game_state['result_message'] = f"Game dimulai! Giliran {game_state['player_names'][game_state['player_ids'][0]]}"
    game_state['dealer_revealed'] = False

def dealer_play():
    while calculate_hand(game_state['dealer_hand']) < 17:
        if not game_state['deck']:
            game_state['deck'] = create_deck()
        game_state['dealer_hand'].append(game_state['deck'].pop())
    game_state['dealer_score'] = calculate_hand(game_state['dealer_hand'])
    game_state['dealer_revealed'] = True

def determine_winner():
    dealer_score = game_state['dealer_score']
    msgs = []
    for pid in game_state['player_ids']:
        pdata = game_state['players'][pid]
        name = game_state['player_names'][pid]
        pscore = pdata['score']
        if pdata['bust']:
            msgs.append(f"{name} BUST ({pscore}) → Dealer menang.")
        elif dealer_score > 21:
            msgs.append(f"{name} menang! (Dealer BUST).")
        elif pscore > dealer_score:
            msgs.append(f"{name} menang! ({pscore} vs {dealer_score}).")
        elif pscore < dealer_score:
            msgs.append(f"{name} kalah ({pscore} vs {dealer_score}).")
        else:
            msgs.append(f"{name} seri dengan Dealer.")
    game_state['result_message'] = ' '.join(msgs)
    game_state['game_over'] = True

def check_all_finished():
    if all(p['is_finished'] for p in game_state['players'].values()) and not game_state['game_over']:
        dealer_play()
        determine_winner()

def next_player():
    start = game_state['current_player_idx']
    for i in range(len(game_state['player_ids'])):
        idx = (start + i + 1) % len(game_state['player_ids'])
        pid = game_state['player_ids'][idx]
        if not game_state['players'][pid]['is_finished']:
            game_state['current_player_idx'] = idx
            return pid
    return None

def register_new_player(name):
    """Daftarkan session saat ini dengan nama. Kembalikan player_id jika berhasil."""
    session_id = session.get('session_id')
    if not session_id:
        session_id = str(uuid.uuid4())
        session['session_id'] = session_id

    # Jika sudah punya player_id, kembalikan
    if session_id in game_state['player_sessions']:
        return game_state['player_sessions'][session_id]

    # Jika game sudah dimulai, tolak
    if game_state['game_started']:
        return None

    # Jika masih ada slot
    if len(game_state['player_ids']) < MAX_PLAYERS:
        new_id = f"player_{len(game_state['player_ids'])+1}_{uuid.uuid4().hex[:4]}"
        game_state['player_ids'].append(new_id)
        game_state['player_sessions'][session_id] = new_id
        game_state['player_names'][new_id] = name
        game_state['players'][new_id] = None  # placeholder, nanti direset
        return new_id
    return None

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('player_name', '').strip()
        if not name:
            return render_template('register.html', error="Nama tidak boleh kosong.")
        if len(name) > 20:
            return render_template('register.html', error="Nama maksimal 20 karakter.")
        player_id = register_new_player(name)
        if player_id is None:
            # Game sudah dimulai atau penuh
            return render_template('register.html', error="Game sedang berlangsung atau sudah penuh. Tunggu game selesai.")
        session['player_name'] = name
        return redirect(url_for('game'))
    return render_template('register.html')

@app.route('/')
def index():
    # Jika sudah login, arahkan ke game
    if session.get('player_name') and session.get('session_id') in game_state['player_sessions']:
        return redirect(url_for('game'))
    return redirect(url_for('register'))

@app.route('/game')
def game():
    if not session.get('player_name') or session.get('session_id') not in game_state['player_sessions']:
        return redirect(url_for('register'))
    player_id = game_state['player_sessions'][session.get('session_id')]
    return render_template('index.html', player_id=player_id, player_name=session['player_name'])

@app.route('/api/start', methods=['POST'])
def start_game():
    # Selalu reset game, meskipun sedang berjalan atau sudah selesai
    reset_game()
    return jsonify({'status': 'success'})

@app.route('/api/status', methods=['GET'])
def get_status():
    session_id = session.get('session_id')
    my_player_id = game_state['player_sessions'].get(session_id) if session_id else None
    my_name = session.get('player_name', '')
    # Data untuk frontend
    dealer_visible = []
    if not game_state['dealer_revealed'] and not game_state['game_over'] and game_state['game_started']:
        dealer_visible = [game_state['dealer_hand'][0]] if game_state['dealer_hand'] else []
    else:
        dealer_visible = game_state['dealer_hand']
    
    players_info = []
    for idx, pid in enumerate(game_state['player_ids']):
        name = game_state['player_names'].get(pid, pid)
        pdata = game_state['players'].get(pid)
        if pdata is None:
            players_info.append({
                'id': pid,
                'name': name,
                'hand': [],
                'score': 0,
                'is_finished': True,
                'bust': False,
                'is_me': (pid == my_player_id)
            })
        else:
            players_info.append({
                'id': pid,
                'name': name,
                'hand': pdata['hand'],
                'score': pdata['score'],
                'is_finished': pdata['is_finished'],
                'bust': pdata['bust'],
                'is_me': (pid == my_player_id)
            })
    
    return jsonify({
        'players': players_info,
        'dealer_hand_visible': dealer_visible,
        'dealer_score': game_state['dealer_score'] if game_state['dealer_revealed'] or game_state['game_over'] else None,
        'current_player_id': game_state['player_ids'][game_state['current_player_idx']] if game_state['player_ids'] and not game_state['game_over'] and game_state['game_started'] else None,
        'game_over': game_state['game_over'],
        'game_started': game_state['game_started'],
        'result_message': game_state['result_message'],
        'dealer_revealed': game_state['dealer_revealed'],
        'my_player_id': my_player_id,
        'my_name': my_name,
        'waiting_for_players': not game_state['game_started'] and len(game_state['player_ids']) < MAX_PLAYERS,
        'max_players': MAX_PLAYERS
    })

@app.route('/api/hit', methods=['POST'])
def hit():
    session_id = session.get('session_id')
    my_player_id = game_state['player_sessions'].get(session_id) if session_id else None
    if not my_player_id:
        return jsonify({'error': 'Anda bukan pemain'}), 403
    if not game_state['game_started']:
        return jsonify({'error': 'Game belum dimulai. Tekan New Game.'}), 400
    if game_state['game_over']:
        return jsonify({'error': 'Game selesai'}), 400
    current_pid = game_state['player_ids'][game_state['current_player_idx']]
    if my_player_id != current_pid:
        current_name = game_state['player_names'].get(current_pid, current_pid)
        return jsonify({'error': f'Bukan giliran Anda. Sekarang giliran {current_name}'}), 400
    player = game_state['players'][my_player_id]
    if player['is_finished']:
        return jsonify({'error': 'Anda sudah selesai.'}), 400
    # Ambil kartu
    if not game_state['deck']:
        game_state['deck'] = create_deck()
    player['hand'].append(game_state['deck'].pop())
    player['score'] = calculate_hand(player['hand'])
    my_name = game_state['player_names'][my_player_id]
    if player['score'] > 21:
        player['bust'] = True
        player['is_finished'] = True
        game_state['result_message'] = f"{my_name} BUST! ({player['score']})"
        nxt = next_player()
        if nxt:
            nxt_name = game_state['player_names'][nxt]
            game_state['result_message'] += f" Giliran {nxt_name}"
        else:
            game_state['result_message'] += " Menunggu dealer..."
        check_all_finished()
    elif player['score'] == 21:
        player['is_finished'] = True
        game_state['result_message'] = f"{my_name} dapat 21! Otomatis Stand."
        nxt = next_player()
        if nxt:
            nxt_name = game_state['player_names'][nxt]
            game_state['result_message'] += f" Giliran {nxt_name}"
        else:
            game_state['result_message'] += " Menunggu dealer..."
        check_all_finished()
    else:
        game_state['result_message'] = f"{my_name} sekarang {player['score']}. Lanjutkan?"
    return jsonify({'status': 'success'})

@app.route('/api/stand', methods=['POST'])
def stand():
    session_id = session.get('session_id')
    my_player_id = game_state['player_sessions'].get(session_id) if session_id else None
    if not my_player_id:
        return jsonify({'error': 'Anda bukan pemain'}), 403
    if not game_state['game_started']:
        return jsonify({'error': 'Game belum dimulai.'}), 400
    if game_state['game_over']:
        return jsonify({'error': 'Game selesai'}), 400
    current_pid = game_state['player_ids'][game_state['current_player_idx']]
    if my_player_id != current_pid:
        current_name = game_state['player_names'].get(current_pid, current_pid)
        return jsonify({'error': f'Bukan giliran Anda. Sekarang giliran {current_name}'}), 400
    player = game_state['players'][my_player_id]
    if player['is_finished']:
        return jsonify({'error': 'Anda sudah selesai.'}), 400
    player['is_finished'] = True
    my_name = game_state['player_names'][my_player_id]
    game_state['result_message'] = f"{my_name} Stand dengan {player['score']}."
    nxt = next_player()
    if nxt:
        nxt_name = game_state['player_names'][nxt]
        game_state['result_message'] += f" Giliran {nxt_name}"
    else:
        game_state['result_message'] += " Menunggu dealer..."
    check_all_finished()
    return jsonify({'status': 'success'})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5050, debug=True)