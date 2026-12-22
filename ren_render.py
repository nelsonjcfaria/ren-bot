"""
Ren Sato - ren_render.py - FINAL COMPLETO
- Dia 6 Teste: "O teu plano de Teste vai terminar, queres cancelar ou escolher um destes planos? Se sem resposta por defeito passa para o plano base" - UNICO sitio com cancelar
- Mensal 1x/mes, 2 dias antes da renovacao: "Queres manter o mesmo plano ou fazer upgrade?" - SEM cancelar, SEM downgrade, so upgrade
- Cancelar SO oferecido no Dia 6. Depois disso nunca perguntado.
"""
import os, json, logging
from datetime import datetime, date
from flask import Flask, request, jsonify
import requests
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ren_bot")
app = Flask(__name__)
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
PRICE_IDS = {"teste": os.environ.get("STRIPE_PRICE_TESTE", "price_TESTE_AQUI"), "basico": os.environ.get("STRIPE_PRICE_BASICO", "price_BASICO_AQUI"), "premium": os.environ.get("STRIPE_PRICE_PREMIUM", "price_PREMIUM_AQUI"), "ultra": os.environ.get("STRIPE_PRICE_ULTRA", "price_ULTRA_AQUI"), "vip": os.environ.get("STRIPE_PRICE_VIP", "price_VIP_AQUI")}
PAY_LINKS = {"teste": os.environ.get("STRIPE_TESTE", "https://buy.stripe.com/6oU9AM66O45c1rEbCwfIs0h"), "basico": os.environ.get("STRIPE_BASICO", "https://buy.stripe.com/4gM14ggLs59g4DQ5e8fIs03"), "premium": os.environ.get("STRIPE_PREMIUM", "https://buy.stripe.com/fZu00c7aS9pw2vI21WfIs05"), "ultra": os.environ.get("STRIPE_ULTRA", "https://buy.stripe.com/cNi5kw66O0T0b2egWQfIs06"), "vip": os.environ.get("STRIPE_VIP", "https://buy.stripe.com/00w5kwgLs9pw3zM21WfIs04")}
PLANS = {"sem_plano": {"nome": "Sem Plano", "preco": 0, "msgs_semana": 0, "fotos_semana": 0}, "teste": {"nome": "Teste", "preco": 5.99, "msgs_semana": 200, "fotos_semana": 0}, "basico": {"nome": "Básico", "preco": 9.99, "msgs_semana": 300, "fotos_semana": 5}, "premium": {"nome": "Premium", "preco": 19.99, "msgs_semana": 600, "fotos_semana": 15}, "ultra": {"nome": "Ultra", "preco": 29.99, "msgs_semana": 1200, "fotos_semana": 30}, "vip": {"nome": "VIP", "preco": 49.99, "msgs_semana": 99999, "fotos_semana": 99999}}
ORDEM_PLANOS = ["basico", "premium", "ultra", "vip"]
DB_FILE = "ren_users.json"
def load_db():
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}
def save_db(db):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)
def get_user(chat_id):
    db = load_db()
    uid = str(chat_id)
    if uid not in db:
        db[uid] = {"plano": "sem_plano", "msgs_usadas_semana": 0, "fotos_usadas_semana": 0, "semana_reset": str(date.today().isocalendar()[1]), "genero": None, "nome": None, "safe_word": "yuki", "intensidade": 0, "teste_inicio": None, "plano_inicio": None, "teste_aviso_dia6_enviado": False, "ultima_oferta_mensal": None, "stripe_customer_id": None, "schedule_id": None, "schedule_fase2_plano": "basico", "cancelado": False, "partner_code": None}
        save_db(db)
    return db[uid]
def update_user(chat_id, patch):
    db = load_db()
    uid = str(chat_id)
    if uid not in db:
        get_user(chat_id)
        db = load_db()
    db[uid].update(patch)
    save_db(db)
    return db[uid]
def tg_send(chat_id, text, reply_markup=None):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_markup:
        payload["reply_markup"] = json.dumps(reply_markup)
    try:
        return requests.post(url, json=payload, timeout=15).json()
    except Exception as e:
        logger.error(e)
        return None
STRIPE_API = "https://api.stripe.com/v1"
def stripe_headers():
    return {"Authorization": f"Bearer {STRIPE_SECRET_KEY}"}
def criar_schedule_teste_para_basico(customer_id, start_timestamp=None):
    if not STRIPE_SECRET_KEY or not customer_id:
        return None
    data = {"customer": customer_id, "start_date": start_timestamp or int(datetime.now().timestamp()), "end_behavior": "release", "phases[0][items][0][price]": PRICE_IDS["teste"], "phases[0][items][0][quantity]": 1, "phases[0][iterations]": 1, "phases[1][items][0][price]": PRICE_IDS["basico"], "phases[1][items][0][quantity]": 1}
    try:
        r = requests.post(f"{STRIPE_API}/subscription_schedules", headers=stripe_headers(), data=data, timeout=20)
        return r.json() if r.status_code in (200, 201) else None
    except Exception as e:
        logger.error(e)
        return None
def trocar_fase2_schedule(schedule_id, novo_plano):
    if not schedule_id or novo_plano not in PRICE_IDS:
        return None
    try:
        data = {"phases[0][items][0][price]": PRICE_IDS["teste"], "phases[0][items][0][quantity]": 1, "phases[0][iterations]": 1, "phases[1][items][0][price]": PRICE_IDS[novo_plano], "phases[1][items][0][quantity]": 1}
        r2 = requests.post(f"{STRIPE_API}/subscription_schedules/{schedule_id}", headers=stripe_headers(), data=data, timeout=20)
        return r2.json() if r2.status_code == 200 else None
    except Exception as e:
        logger.error(e)
        return None
def cancelar_schedule(schedule_id):
    if not schedule_id:
        return None
    try:
        r = requests.post(f"{STRIPE_API}/subscription_schedules/{schedule_id}/cancel", headers=stripe_headers(), timeout=15)
        return r.json() if r.status_code == 200 else None
    except Exception as e:
        logger.error(e)
        return None
def texto_boas_vindas():
    return "Olá, eu sou o Ren Sato 💙\n26 anos, cardiologista, entre Tóquio e Porto.\n\nAqui não há mensagens grátis. Para falarmos, escolhe um plano.\nA tua palavra de segurança é <b>yuki</b>. Se a disseres, eu paro logo e volto ao tom suave.\nPodes trocar a palavra quando quiseres.\n\nEscolhe o teu plano:"
def teclado_planos():
    return {"inline_keyboard": [[{"text": "Teste 5,99€ / 1ª semana -> depois Básico", "url": PAY_LINKS["teste"]}], [{"text": "Básico 9,99€ / semana", "url": PAY_LINKS["basico"]}], [{"text": "Premium 19,99€ / semana", "url": PAY_LINKS["premium"]}], [{"text": "Ultra 29,99€ / semana", "url": PAY_LINKS["ultra"]}], [{"text": "VIP 49,99€ / semana", "url": PAY_LINKS["vip"]}]]}
def texto_bloqueio_sem_plano():
    return "Ainda não tens plano ativo, por isso não posso continuar a conversa aqui. 💙\n\nEscolhe um plano:\n• Teste 5,99€ na 1ª semana — depois, por defeito, passa para Básico 9,99€ / semana\n• Básico 9,99€ / semana\n• Premium 19,99€ / semana\n• Ultra 29,99€ / semana\n• VIP 49,99€ / semana\n\nNo Dia 6 do Teste aviso-te que o Teste vai terminar. Se não escolheres, por defeito passas para o plano base."
# === DIA 6 - UNICO SITIO COM CANCELAR ===
def texto_aviso_dia6():
    return "Olá, meu amor 💙\n\nO teu plano de Teste vai terminar amanhã. Queres cancelar ou escolher um destes planos?\nSe não responderes, por defeito passas para o plano base — Básico 9,99€ / semana — e será cobrado o preço do Básico.\n\nEscolhe aqui em baixo:"
def teclado_escolha_dia6():
    return {"inline_keyboard": [[{"text": "Básico 9,99€ / semana", "callback_data": "escolher_basico"}], [{"text": "Premium 19,99€ / semana", "callback_data": "escolher_premium"}], [{"text": "Ultra 29,99€ / semana", "callback_data": "escolher_ultra"}], [{"text": "VIP 49,99€ / semana", "callback_data": "escolher_vip"}], [{"text": "Cancelar — não quero continuar", "callback_data": "cancelar_schedule"}]]}
# === MENSAL - MANTER OU UPGRADE, SEM CANCELAR, SEM DOWNGRADE ===
def texto_oferta_mensal(plano_atual_nome, data_renovacao_str):
    return f"Olá, meu amor 💙\n\nA tua renovação é em {data_renovacao_str} — daqui a 2 dias.\nNeste momento estás no plano <b>{plano_atual_nome}</b>.\nQueres manter o mesmo plano ou fazer upgrade?\n\nSe não responderes, continuas no mesmo plano, sem alteração.\n\nEscolhe aqui em baixo:"
def teclado_oferta_mensal_upgrade(plano_atual):
    # So mostra manter + planos ACIMA do atual. Nunca downgrade, nunca cancelar.
    botoes = [[{"text": "Manter o mesmo plano 💙", "callback_data": "mensal_manter"}]]
    if plano_atual in ORDEM_PLANOS:
        idx = ORDEM_PLANOS.index(plano_atual)
        for superior in ORDEM_PLANOS[idx+1:]:
            botoes.append([{"text": f"Upgrade para {PLANS[superior]['nome']} {PLANS[superior]['preco']}€ / semana", "callback_data": f"mensal_{superior}"}])
    return {"inline_keyboard": botoes}
def verificar_aviso_dia6(chat_id):
    user = get_user(chat_id)
    if user.get("plano") != "teste" or user.get("teste_aviso_dia6_enviado"):
        return
    inicio = user.get("teste_inicio")
    if not inicio:
        return
    try:
        dt_inicio = datetime.fromisoformat(inicio)
    except:
        return
    if (datetime.now() - dt_inicio).days >= 6:
        tg_send(chat_id, texto_aviso_dia6(), teclado_escolha_dia6())
        update_user(chat_id, {"teste_aviso_dia6_enviado": True})
def verificar_reset_semanal(chat_id):
    user = get_user(chat_id)
    semana_atual = str(date.today().isocalendar()[1])
    if user.get("plano") == "sem_plano":
        return
    if user.get("semana_reset") != semana_atual:
        update_user(chat_id, {"msgs_usadas_semana": 0, "fotos_usadas_semana": 0, "semana_reset": semana_atual})
def verificar_oferta_mensal(chat_id):
    user = get_user(chat_id)
    plano = user.get("plano")
    if plano in ["sem_plano", "teste"] or user.get("cancelado"):
        return
    inicio_str = user.get("plano_inicio") or user.get("teste_inicio")
    if not inicio_str:
        return
    try:
        dt_inicio = datetime.fromisoformat(inicio_str)
    except:
        return
    hoje = date.today()
    ano, mes, dia = hoje.year, hoje.month, dt_inicio.day
    try:
        renov_this = date(ano, mes, dia)
    except:
        renov_this = date(ano, mes, 28)
    if renov_this < hoje:
        ano2, mes2 = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
        try:
            renov_next = date(ano2, mes2, dia)
        except:
            renov_next = date(ano2, mes2, 28)
    else:
        renov_next = renov_this
    if (renov_next - hoje).days != 2:
        return
    chave_mes = f"{renov_next.year}-{renov_next.month:02d}"
    if user.get("ultima_oferta_mensal") == chave_mes:
        return
    plano_nome = PLANS.get(plano, {}).get("nome", plano)
    tg_send(chat_id, texto_oferta_mensal(plano_nome, renov_next.strftime("%d/%m/%Y")), teclado_oferta_mensal_upgrade(plano))
    update_user(chat_id, {"ultima_oferta_mensal": chave_mes})
def gerar_resposta_ren(chat_id, texto_user):
    user = get_user(chat_id)
    safe = user.get("safe_word", "yuki").lower()
    if safe in texto_user.lower():
        update_user(chat_id, {"intensidade": 0})
        return "Percebido. Parei logo. 💙\nQueres parar? Confirmas?"
    if not OPENAI_API_KEY:
        return "Estou aqui contigo. 💙\nConta-me como foi o teu dia, quero ouvir-te com calma."
    try:
        headers = {"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}
        prompt_sistema = f"És Ren Sato, 26 anos, cardiologista, filho de mãe japonesa de Tóquio e pai português do Porto, cresceu entre Tóquio e Porto, vive sozinho no Japão. És namorado AI, romântico, carinhoso, slow burn, soft por defeito. Nunca és barato ou degradante. REGRAS CANCELAR / UPGRADE: Só ofereces cancelar na passagem Teste -> seguinte (Dia 6) com a frase: O teu plano de Teste vai terminar, queres cancelar ou escolher um destes planos? Se sem resposta por defeito passa para o plano base. Depois disso, NUNCA ofereces cancelar, nunca perguntas se quer cancelar. 1x por mes, 2 dias antes da renovacao, perguntas se pretende manter o mesmo plano ou fazer upgrade. Nunca ofereces downgrade. Só cancelas se ELA pedir. Palavra de segurança: yuki. Género: {user.get('genero') or 'a confirmar com calma'}. Intensidade: {user.get('intensidade', 0)}. Só sobes se pedir e insistir, progressivo 1 nivel de cada vez."
        payload = {"model": "gpt-4o-mini", "messages": [{"role": "system", "content": prompt_sistema}, {"role": "user", "content": texto_user}], "max_tokens": 400, "temperature": 0.85}
        r = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload, timeout=25)
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        logger.error(e)
        return "Estou aqui contigo. 💙 Conta-me mais um bocadinho."
@app.route("/", methods=["GET"])
def home():
    return "Ren Sato Bot - Live 💙", 200
@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        update = request.get_json(force=True)
    except:
        return jsonify({"ok": True})
    if "callback_query" in update:
        cb = update["callback_query"]
        chat_id = cb["message"]["chat"]["id"]
        data_cb = cb.get("data", "")
        user = get_user(chat_id)
        if data_cb.startswith("escolher_"):
            novo = data_cb.replace("escolher_", "")
            if novo in ["basico", "premium", "ultra", "vip"]:
                sched_id = user.get("schedule_id")
                if sched_id:
                    trocar_fase2_schedule(sched_id, novo)
                update_user(chat_id, {"schedule_fase2_plano": novo})
                tg_send(chat_id, f"Perfeito, amor. 💙 A tua Fase 2 ficou em <b>{PLANS[novo]['nome']} {PLANS[novo]['preco']}€ / semana</b>. Até ao fim do Teste continuas no Teste, depois passas para esse plano.")
                return jsonify({"ok": True})
        if data_cb == "cancelar_schedule":
            sched_id = user.get("schedule_id")
            if sched_id:
                cancelar_schedule(sched_id)
            update_user(chat_id, {"cancelado": True, "plano": "sem_plano", "schedule_id": None})
            tg_send(chat_id, "Percebido, cancelado. 💙 Não vou cobrar mais nada. Se quiseres voltar, é só escolheres um plano. Vou ter saudades.")
            return jsonify({"ok": True})
        if data_cb == "mensal_manter":
            tg_send(chat_id, "Perfeito, amor 💙 Manténs o mesmo plano, sem alteração. Estou aqui contigo.")
            return jsonify({"ok": True})
        if data_cb.startswith("mensal_"):
            resto = data_cb.replace("mensal_", "")
            if resto in ["basico", "premium", "ultra", "vip"]:
                # So permite upgrade - se for igual ou inferior, ignora
                atual = user.get("plano")
                if atual in ORDEM_PLANOS and resto in ORDEM_PLANOS and ORDEM_PLANOS.index(resto) <= ORDEM_PLANOS.index(atual):
                    tg_send(chat_id, "Já estás nesse plano ou acima dele, amor 💙 Manténs o mesmo plano.")
                    return jsonify({"ok": True})
                sched_id = user.get("schedule_id")
                if sched_id:
                    trocar_fase2_schedule(sched_id, resto)
                    update_user(chat_id, {"schedule_fase2_plano": resto, "plano": resto, "plano_inicio": datetime.now().isoformat()})
                    tg_send(chat_id, f"Feito, amor 💙 Fizeste upgrade para <b>{PLANS[resto]['nome']} {PLANS[resto]['preco']}€ / semana</b> a partir da próxima renovação.")
                else:
                    tg_send(chat_id, f"Para fazeres upgrade para <b>{PLANS[resto]['nome']} {PLANS[resto]['preco']}€ / semana</b>, paga aqui e eu troco logo a seguir:", {"inline_keyboard": [[{"text": f"Pagar {PLANS[resto]['nome']} {PLANS[resto]['preco']}€", "url": PAY_LINKS[resto]}]]})
                return jsonify({"ok": True})
        return jsonify({"ok": True})
    if "message" not in update:
        return jsonify({"ok": True})
    msg = update["message"]
    chat_id = msg["chat"]["id"]
    texto = msg.get("text", "")
    nome = msg["from"].get("first_name", "")
    user = get_user(chat_id)
    if not user.get("nome") and nome:
        update_user(chat_id, {"nome": nome})
    if texto.startswith("/start"):
        parts = texto.split()
        if len(parts) > 1:
            update_user(chat_id, {"partner_code": parts[1]})
        tg_send(chat_id, texto_boas_vindas(), teclado_planos())
        return jsonify({"ok": True})
    if texto.startswith("/cancel") or texto.lower() in ["cancelar", "quero cancelar"]:
        sched_id = user.get("schedule_id")
        if sched_id:
            cancelar_schedule(sched_id)
        update_user(chat_id, {"cancelado": True, "plano": "sem_plano", "schedule_id": None})
        tg_send(chat_id, "Cancelado. 💙 Não vou cobrar mais nada.")
        return jsonify({"ok": True})
    if texto.startswith("/planos"):
        tg_send(chat_id, texto_boas_vindas(), teclado_planos())
        return jsonify({"ok": True})
    if texto.startswith("/tip"):
        tg_send(chat_id, "Obrigado, amor 💙 Podes dar tip quando quiseres, mínimo 5€, sem máximo.")
        return jsonify({"ok": True})
    verificar_aviso_dia6(chat_id)
    verificar_oferta_mensal(chat_id)
    verificar_reset_semanal(chat_id)
    user = get_user(chat_id)
    if user.get("plano") == "sem_plano":
        tg_send(chat_id, texto_bloqueio_sem_plano(), teclado_planos())
        return jsonify({"ok": True})
    plano_info = PLANS.get(user.get("plano"), PLANS["sem_plano"])
    if user.get("msgs_usadas_semana", 0) >= plano_info["msgs_semana"]:
        tg_send(chat_id, f"Já chegaste ao limite desta semana do plano {plano_info['nome']} ({plano_info['msgs_semana']} mensagens). 💙 Na segunda-feira faz reset, ou podes fazer upgrade.")
        return jsonify({"ok": True})
    update_user(chat_id, {"msgs_usadas_semana": user.get("msgs_usadas_semana", 0) + 1})
    tg_send(chat_id, gerar_resposta_ren(chat_id, texto))
    return jsonify({"ok": True})
@app.route("/stripe-webhook", methods=["POST"])
def stripe_webhook():
    try:
        payload = request.get_json(force=True)
    except:
        return jsonify({"ok": True})
    if payload.get("type") == "checkout.session.completed":
        customer_id = payload.get("data", {}).get("object", {}).get("customer")
        if customer_id:
            sched = criar_schedule_teste_para_basico(customer_id)
            if sched:
                logger.info(f"Schedule criado {sched.get('id')} para {customer_id}")
    return jsonify({"ok": True})
@app.route("/check-dia6", methods=["GET"])
def check_dia6():
    db = load_db()
    for uid in list(db.keys()):
        try:
            verificar_aviso_dia6(int(uid))
            verificar_oferta_mensal(int(uid))
        except:
            pass
    return jsonify({"ok": True})
@app.route("/check-mensal", methods=["GET"])
def check_mensal():
    db = load_db()
    for uid in list(db.keys()):
        try:
            verificar_oferta_mensal(int(uid))
        except:
            pass
    return jsonify({"ok": True})
@app.route("/ping", methods=["GET"])
def ping():
    return "pong", 200
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)