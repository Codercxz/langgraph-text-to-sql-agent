"use strict";

const byId = (id) => document.getElementById(id);
const form = byId("query-form");
const question = byId("question");
const submit = byId("submit");
const status = byId("status");
const error = byId("error");
const sqlPanel = byId("sql-panel");
const resultPanel = byId("result-panel");

function element(tag, content) {
  const el = document.createElement(tag);
  el.textContent = content;
  return el;
}

async function loadSchema() {
  const response = await fetch("/api/schema");
  if (!response.ok) throw new Error("Database schema unavailable.");
  const data = await response.json();
  byId("database").textContent = data.database;
  byId("model").textContent = "Ollama · " + data.model;
  for (const table of data.tables) {
    const details = document.createElement("details");
    details.append(element("summary", table.name));
    const columns = document.createElement("ul");
    for (const column of table.columns) {
      columns.append(element("li", column.name + (column.type ? " · " + column.type : "")));
    }
    details.append(columns);
    byId("tables").append(details);
  }
  const examples = byId("examples");
  for (const example of data.examples) {
    const button = element("button", example);
    button.type = "button";
    button.addEventListener("click", () => {
      question.value = example;
      question.focus();
    });
    examples.append(button);
  }
  examples.hidden = data.examples.length === 0;
}

function showResults(data) {
  const table = byId("results");
  table.replaceChildren();
  const heading = table.createTHead().insertRow();
  for (const column of data.columns) {
    const header = element("th", column);
    header.scope = "col";
    heading.append(header);
  }
  const body = table.createTBody();
  for (const row of data.rows) {
    const view = body.insertRow();
    for (const value of row) {
      const cell = view.insertCell();
      cell.textContent = value === null ? "NULL" : value;
      if (value === null) cell.className = "null";
    }
  }
  const count = data.rows.length;
  byId("row-count").textContent = data.truncated
    ? "Showing first " + count + " rows"
    : count + (count === 1 ? " row" : " rows");
  resultPanel.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submit.disabled) return;
  const prompt = question.value.trim();
  if (!prompt) {
    question.focus();
    return;
  }
  error.hidden = true;
  sqlPanel.hidden = true;
  resultPanel.hidden = true;
  submit.disabled = true;
  status.textContent = "Waiting for Ollama…";
  try {
    const response = await fetch("/api/query", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({question: prompt}),
    });
    const data = await response.json();
    if (data.sql) {
      byId("sql").textContent = data.sql;
      byId("explanation").textContent = data.explanation || "";
      sqlPanel.hidden = false;
    }
    if (!response.ok) {
      throw new Error(data.detail ? data.error + " " + data.detail : data.error);
    }
    showResults(data);
    status.textContent = "Query complete.";
  } catch (issue) {
    error.textContent = issue.message;
    error.hidden = false;
    status.textContent = "";
  } finally {
    submit.disabled = false;
  }
});

loadSchema().catch(() => {
  byId("database").textContent = "Database schema unavailable.";
});
