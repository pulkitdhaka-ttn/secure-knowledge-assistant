"use strict";

const form = document.getElementById("ask-form");
const keyInput = document.getElementById("api-key");
const questionInput = document.getElementById("question");
const askButton = document.getElementById("ask-btn");
const results = document.getElementById("results");

const UNKNOWN_ANSWER = "I don't know";

function makeCard(className) {
  const card = document.createElement("div");
  card.className = "card " + className;
  results.prepend(card);
  return card;
}

function addText(card, tag, className, text) {
  const el = document.createElement(tag);
  el.className = className;
  // textContent only: answers are never interpreted as HTML
  el.textContent = text;
  card.appendChild(el);
}

function renderAnswer(card, question, answer) {
  card.replaceChildren();
  addText(card, "p", "q", question);

  const lines = answer.split("\n");
  const citationIndex = lines.findIndex((line) => line.startsWith("Citation:"));
  const body = (citationIndex === -1 ? lines : lines.slice(0, citationIndex)).join("\n").trim();
  const citation = citationIndex === -1 ? "" : lines.slice(citationIndex).join("\n").trim();

  addText(card, "p", "a", body || answer);
  if (citation) {
    addText(card, "p", "citation", citation);
  }
  if (answer.trim() === UNKNOWN_ANSWER) {
    card.classList.add("unknown");
  }
}

function renderError(card, question, message) {
  card.replaceChildren();
  card.className = "card error";
  addText(card, "p", "q", question);
  addText(card, "p", "a", message);
}

async function ask(apiKey, question) {
  const response = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-API-Key": apiKey },
    body: JSON.stringify({ question }),
  });
  if (response.status === 401) {
    throw new Error("Invalid or missing API key.");
  }
  if (!response.ok) {
    throw new Error("The assistant could not answer right now (HTTP " + response.status + ").");
  }
  const data = await response.json();
  return data.answer;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question) {
    return;
  }

  askButton.disabled = true;
  const card = makeCard("pending");
  addText(card, "p", "q", question);
  addText(card, "p", "a", "Thinking...");

  try {
    const answer = await ask(keyInput.value.trim(), question);
    card.className = "card";
    renderAnswer(card, question, answer);
    questionInput.value = "";
  } catch (error) {
    renderError(card, question, error.message);
  } finally {
    askButton.disabled = false;
    questionInput.focus();
  }
});

questionInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    form.requestSubmit();
  }
});
