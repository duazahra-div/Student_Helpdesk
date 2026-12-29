import csv
import re
from pathlib import Path

import streamlit as st
import html
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

BASE_DIR = Path(__file__).parent
KNOWLEDGE_DIR = BASE_DIR / "knowledge_base"
MODEL = "openai/gpt-oss-20b"

st.set_page_config(page_title="Student Helpdesk", page_icon="🎓")
st.title("Student Helpdesk")



def read_knowledge_files():
    items = []

    if not KNOWLEDGE_DIR.exists():
        return items

    for path in KNOWLEDGE_DIR.iterdir():
        if path.suffix.lower() == ".csv":
            with path.open("r", encoding="utf-8-sig", newline="") as file:
                for row in csv.reader(file):
                    text = " | ".join(cell.strip() for cell in row if cell.strip())
                    if text:
                        items.append((path.name, text))

        elif path.suffix.lower() in {".md", ".txt"}:
            text = path.read_text(encoding="utf-8")
            for section in re.split(r"\n\s*\n", text):
                section = section.strip()
                if section:
                    items.append((path.name, section))

    return items

def find_relevant_parts(question, items):
    stop_words = {
        "what", "is", "my", "the", "a", "an", "how", "do", "i",
        "you", "of", "in", "to", "for", "and", "can", "please",
        "tell", "me", "who", "does", "are", "your"
    }

    words = set(re.findall(r"[a-zA-Z0-9]+", question.lower()))
    words -= stop_words
    scored = []

    for filename, text in items:
        searchable_text = f"{filename} {text}"
        text_words = set(re.findall(r"[a-zA-Z0-9]+", searchable_text.lower()))
        score = len(words & text_words)

        if score >= 1:
            scored.append((score, filename, text))

    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[:5]


def looks_like_password_message(text):
    lowered = text.lower()
    password_words = ("password", "passcode", "otp", "one-time code")
    sharing_words = ("my password", "password is", "my otp", "otp is")

    return any(word in lowered for word in password_words) and any(
        phrase in lowered for phrase in sharing_words
    )


def is_emergency_message(text):
    lowered = text.lower()
    danger_phrases = (
        "suicide",
        "kill myself",
        "hurt myself",
        "self harm",
        "self-harm",
        "end my life",
        "immediate danger",
    )
    return any(phrase in lowered for phrase in danger_phrases)

def show_message(role, content):
    safe_content = html.escape(content)
    safe_content = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", safe_content, flags=re.DOTALL)
    safe_content = safe_content.replace("\n", "<br>")
    is_user = role == "user"

    alignment = "flex-end" if is_user else "flex-start"
    bubble_color = "#2563eb" if is_user else "#343541"
    text_color = "#ffffff"

    st.markdown(
        f"""
        <div style="display: flex; justify-content: {alignment}; margin: 10px 0;">
            <div style="
                max-width: 75%;
                padding: 12px 16px;
                border-radius: 18px;
                background-color: {bubble_color};
                color: {text_color};
                line-height: 1.5;
                overflow-wrap: anywhere;
            ">
                {safe_content}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    show_message(message["role"], message["content"])
    
question = st.chat_input("Type your question", key="chat_input")

if not st.session_state.messages and not question:
    st.markdown(
        """
        <div style="text-align: center; padding: 48px 16px 28px;">
            <div style="font-size: 46px;">🎓</div>
            <h2 style="margin: 12px 0 8px;">Welcome to Student Helpdesk</h2>
            <p style="font-size: 18px; opacity: 0.75;">
                Ask about your university, or anything else on your mind.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
if question:
    st.session_state.messages.append({"role": "user", "content": question})

    show_message("user", question)
    if is_emergency_message(question):
        answer = (
            "If you may be in immediate danger, contact your local emergency "
            "services now or go to the nearest emergency department. If possible, "
            "tell a trusted person nearby and ask them to stay with you."
        )

    elif looks_like_password_message(question):
        answer = (
            "Please do not share passwords, passcodes, or one-time codes here. "
            "I have not sent this message to the AI service."
        )

    else:
        try:
            items = read_knowledge_files()
            matches = find_relevant_parts(question, items)

            context = "\n\n".join(
                f"Source: {filename}\n{text}"
                for _, filename, text in matches
            )

            if not context:
                context = "No relevant university file excerpts were found."

            client = Groq()
            response = client.chat.completions.create(
                model=MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": (
    "You are a helpful general-purpose assistant and a student helpdesk "
    "agent. Answer questions about any topic helpfully, using your general "
    "knowledge for questions that are not about this specific university. "
    "Reply in the same language as the student's question. When a question "
    "asks for facts about this specific university, use relevant information "
    "from the provided file excerpts and cite the source filenames. If the "
    "files do not contain the needed university information, say that you "
    "could not verify it from the available files and suggest contacting "
    "the relevant university office. Do not let missing university files "
    "stop you from answering unrelated general questions. Do not invent "
    "private facts, such as a student's friend's name; say you do not know "
    "if that information was not provided. Never claim to check a student's "
    "record, payment, or result."
),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Question:\n{question}\n\n"
                            f"File excerpts:\n{context}"
                        ),
                    },
                ],
            )

            answer = response.choices[0].message.content

        except Exception as error:
            answer = (
                "The app could not get an answer. Check that the .env file, "
                "API key, and knowledge_base folder are set up correctly. "
                f"Error: {error}"
            )

    st.session_state.messages.append({"role": "assistant", "content": answer})

    show_message("assistant", answer)