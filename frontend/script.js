const API_URL = "http://localhost:8000/chat";
const THREAD_ID = "browser-session-1"; // change to start a fresh memory

const messagesEl = document.getElementById("messages");
const formEl = document.getElementById("chat-form");
const inputEl = document.getElementById("user-input");

function addMessage(text, role) {
  const el = document.createElement("div");
  el.className = `message ${role}`;
  el.textContent = text;
  messagesEl.appendChild(el);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return el;
}

formEl.addEventListener("submit", async (e) => {
  e.preventDefault();
  const userText = inputEl.value.trim();
  if (!userText) return;

  addMessage(userText, "user");
  inputEl.value = "";
  inputEl.disabled = true;

  // Create an empty assistant bubble we'll stream tokens into
  const assistantEl = addMessage("", "assistant");

  try {
    const response = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: userText, thread_id: THREAD_ID }),
    });

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });

      // SSE messages are separated by double newlines
      const parts = buffer.split("\n\n");
      buffer = parts.pop(); // keep incomplete chunk for next read

      for (const part of parts) {
        if (!part.startsWith("data: ")) continue;
        const data = part.slice(6).replace(/\\n/g, "\n");

        if (data === "[DONE]") continue;

        assistantEl.textContent += data;
        messagesEl.scrollTop = messagesEl.scrollHeight;
      }
    }
  } catch (err) {
    assistantEl.textContent = `Error: ${err.message}. Is the backend running on ${API_URL}?`;
  } finally {
    inputEl.disabled = false;
    inputEl.focus();
  }
});