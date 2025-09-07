# poc_request.py
# ------------------------------------------------------------
# Page "Lancer un POC" : formulaire + sauvegarde + envoi d'e-mails
# ------------------------------------------------------------
import os
import re
import json
import smtplib
from email.message import EmailMessage
from datetime import datetime
from typing import Optional

import streamlit as st

# 1) DOIT être la toute première commande Streamlit
st.set_page_config(
    page_title="Lancer un POC — Everboarding",
    page_icon="🚀",
    layout="centered",
)

# (Optionnel) petit debug pour vérifier les secrets en cloud/local
if st.sidebar.toggle("🔧 Debug secrets (dev)", value=False):
    st.sidebar.subheader("SECRETS KEYS")
    st.sidebar.json(list(st.secrets.keys()))
    st.sidebar.subheader("[mail] or [smtp]")
    st.sidebar.json(st.secrets.get("mail", st.secrets.get("smtp", {})))


# ----------------------
# Constantes / dossiers
# ----------------------
DATA_DIR = "data"
REQ_DIR = os.path.join(DATA_DIR, "poc_requests")
os.makedirs(REQ_DIR, exist_ok=True)


# ----------------------
# Utils
# ----------------------
def slug(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", (s or "").strip())
    return re.sub(r"-+", "-", s).strip("-").lower() or "x"


def valid_email(addr: str) -> bool:
    """Accepte tout email bien formé (on ne restreint plus aux domaines 'pro')."""
    return bool(re.match(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$", (addr or "").strip()))


def _lower_keys(d: dict) -> dict:
    """Renvoie une copie du dict avec clés en minuscules (utile pour TOML)."""
    return {str(k).lower(): v for k, v in (d or {}).items()}


def _mail_conf():
    """
    Récupère la conf SMTP depuis [mail] ou [smtp] dans secrets.
    Clés acceptées (insensibles à la casse) :
      - SMTP_HOST / host
      - SMTP_PORT / port
      - SMTP_USER / user
      - SMTP_PASS / password      <-- mettez le mot de passe d’app **sans espaces**
      - SMTP_TLS  / tls  (bool)
      - FROM_NAME, FROM_EMAIL, from (ou from="Nom <email>")
      - POC_ADMIN_EMAIL / internal_to
    """
    raw = st.secrets.get("mail", st.secrets.get("smtp", {}))
    smtp = _lower_keys(dict(raw))

    host = smtp.get("smtp_host") or smtp.get("host")
    port = int(smtp.get("smtp_port") or smtp.get("port") or 587)
    user = smtp.get("smtp_user") or smtp.get("user")
    pwd  = smtp.get("smtp_pass") or smtp.get("password")  # <— **sans espaces**
    tls  = smtp.get("smtp_tls")
    if tls is None:
        tls = smtp.get("tls", True)

    from_name  = smtp.get("from_name", "Équipe Everboarding")
    from_email = smtp.get("from_email") or user
    sender     = smtp.get("from") or f"{from_name} <{from_email}>"

    internal_to = (
        smtp.get("poc_admin_email")
        or smtp.get("internal_to")
        or from_email
    )

    return {
        "host": host,
        "port": port,
        "user": user,
        "pwd": pwd,
        "tls": bool(tls),
        "sender": sender,
        "internal_to": internal_to,
    }


def send_mail(subject: str, body_html: str, to: str,
              attachments: Optional[list] = None,
              cc: Optional[list] = None) -> bool:
    cfg = _mail_conf()
    host, port, user, pwd, use_tls = cfg["host"], cfg["port"], cfg["user"], cfg["pwd"], cfg["tls"]
    sender = cfg["sender"]

    if not all([host, port, user, pwd, sender]):
        st.warning("SMTP non configuré (secrets.toml). Demande sauvegardée, aucun mail envoyé.")
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg.set_content("Version texte : ouvrez en HTML.")
    msg.add_alternative(f"<html><body>{body_html}</body></html>", subtype="html")

    for att in attachments or []:
        fname, mime, b = att  # (nom, mimetype, bytes)
        maintype, _, subtype = mime.partition("/")
        msg.add_attachment(b, maintype=maintype, subtype=subtype or "octet-stream", filename=fname)

    try:
        with smtplib.SMTP(host, port, timeout=20) as s:
            if use_tls:
                s.starttls()
            s.login(user, pwd)
            s.send_message(msg)
        return True
    except Exception as e:
        st.error(f"Erreur SMTP : {e}")
        return False


# ----------------------
# UI
# ----------------------
st.title("🚀 Lancer un POC — Everboarding")
st.markdown(
    "Partagez 4 slides max (ou un extrait texte). "
    "Nous revenons vers vous sous 24h avec un mini-EVB prêt à tester."
)

with st.form("poc_form", clear_on_submit=False):
    col1, col2 = st.columns(2)
    with col1:
        company = st.text_input("Entreprise*", placeholder="Nom de l’entreprise")
        name = st.text_input("Prénom & Nom*", placeholder="Votre nom")
        role = st.text_input("Fonction", placeholder="Ex : Responsable Formation")
    with col2:
        email = st.text_input("E-mail*", placeholder="prenom.nom@exemple.com")
        phone = st.text_input("Téléphone (optionnel)")

    training_title = st.text_input("Intitulé de la formation (ou thème clé)*", placeholder="Ex : Management Essentials")
    notes = st.text_area("Contexte (optionnel)", height=100, placeholder="Dites-nous en 2–3 phrases vos attentes.")

    st.markdown("**Contenu source** (au moins un des deux) :")
    ppt = st.file_uploader("📂 Téléchargez un PPTX (4 slides max)", type=["pptx"])
    pasted = st.text_area("…ou collez un extrait texte (1 'slide')", height=160)

    agree = st.checkbox("J’autorise Everboarding à traiter ces données pour préparer un POC (RGPD) *")

    submitted = st.form_submit_button("📨 Envoyer ma demande")

# ----------------------
# Traitement
# ----------------------
if submitted:
    content_ok = bool(ppt) or bool((pasted or "").strip())
    if not (company and name and training_title and valid_email(email) and agree and content_ok):
        st.error("Merci de remplir les champs requis (email valide, contenu **PPTX ou texte**).")
        st.stop()

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    rid = f"{ts}_{slug(company)}_{slug(email)}"
    dest = os.path.join(REQ_DIR, rid)
    os.makedirs(dest, exist_ok=True)

    meta = {
        "req_id": rid,
        "company": company,
        "name": name,
        "role": role,
        "email": email,
        "phone": phone,
        "training_title": training_title,
        "notes": notes,
        "created_at": datetime.utcnow().isoformat() + "Z",
        "has_pptx": bool(ppt),
        "has_text": bool((pasted or "").strip()),
    }
    with open(os.path.join(dest, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    attachments = []
    if ppt is not None:
        ppt_bytes = ppt.read()
        with open(os.path.join(dest, "slides.pptx"), "wb") as f:
            f.write(ppt_bytes)
        attachments.append((
            "slides.pptx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            ppt_bytes,
        ))

    if (pasted or "").strip():
        text_clean = (pasted or "").strip()
        with open(os.path.join(dest, "pasted.txt"), "w", encoding="utf-8") as f:
            f.write(text_clean)
        attachments.append(("pasted.txt", "text/plain", text_clean.encode("utf-8")))

    # Emails
    mail_cfg = _mail_conf()
    internal_to = mail_cfg["internal_to"]

    admin_html = f"""
    <h2>Nouvelle demande de POC</h2>
    <p><b>ID :</b> {rid}</p>
    <ul>
      <li><b>Entreprise :</b> {company}</li>
      <li><b>Nom :</b> {name}</li>
      <li><b>Fonction :</b> {role or "-"}</li>
      <li><b>Email :</b> {email}</li>
      <li><b>Téléphone :</b> {phone or "-"}</li>
      <li><b>Formation :</b> {training_title}</li>
    </ul>
    <p><b>Contexte :</b><br>{(notes or "").replace("\n", "<br>")}</p>
    <p>Dossier local : <code>{dest}</code></p>
    """

    ok_admin = send_mail(
        subject=f"[EVB] Demande de POC — {company}",
        body_html=admin_html,
        to=internal_to,
        attachments=attachments,
    )

    user_html = f"""
    <h2>Merci {name} !</h2>
    <p>Nous avons bien reçu votre demande de POC pour la formation <b>{training_title}</b>.</p>
    <p>Référence : <b>{rid}</b>. Nous revenons vers vous sous 24h ouvrées.</p>
    <p>— L’équipe Everboarding</p>
    """
    ok_user = send_mail(
        subject="Votre demande de POC — Everboarding",
        body_html=user_html,
        to=email,
    )

    st.success(f"✅ Demande envoyée ! Référence : **{rid}**")
    st.info("Vous recevrez un email de confirmation. Nous revenons vers vous sous 24h.")
    st.caption("Si vous exécutez en local, ajustez l’URL ci-dessous vers votre admin.")
    st.link_button("Ouvrir l’admin des demandes", "http://localhost:8513")


