document.addEventListener("DOMContentLoaded", () => {
  const widget = document.querySelector(".fresh-chat");
  if (!widget) return;

  const panel = document.getElementById("freshChatPanel");
  const openers = document.querySelectorAll("[data-chat-open]");
  const close = widget.querySelector(".fresh-chat-close");
  const form = document.getElementById("freshChatForm");
  const input = document.getElementById("freshChatInput");
  const messages = document.getElementById("freshChatMessages");
  const sendButton = form.querySelector("button[type='submit']");
  const csrfToken = form.querySelector("input[name='csrfmiddlewaretoken']").value;

  const setOpen = (isOpen) => {
    panel.hidden = !isOpen;
    openers.forEach((opener) => opener.setAttribute("aria-expanded", String(isOpen)));
    if (isOpen) input.focus();
  };

  const addMessage = (text, role, isError) => {
    const message = document.createElement("p");
    message.className = `fresh-chat-message ${role}${isError ? " error" : ""}`;
    message.textContent = text;
    messages.appendChild(message);
    messages.scrollTop = messages.scrollHeight;
  };

  openers.forEach((opener) => opener.addEventListener("click", () => setOpen(true)));
  close.addEventListener("click", () => setOpen(false));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question || sendButton.disabled) return;

    addMessage(question, "user", false);
    input.value = "";
    sendButton.disabled = true;

    try {
      const response = await fetch(widget.dataset.chatUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ question }),
      });
      let data;
      try {
        data = await response.json();
      } catch {
        throw new Error("The chatbot returned an invalid response. Please try again.");
      }
      if (!response.ok) throw new Error(data.error || "The chatbot could not respond.");
      addMessage(data.answer, "assistant", false);
    } catch (error) {
      addMessage(error.message || "Connection error. Please try again.", "assistant", true);
    } finally {
      sendButton.disabled = false;
      input.focus();
    }
  });
});
