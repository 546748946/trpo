const heading = document.querySelector("#page-title");
const list = document.querySelector("#article-list");
const form = document.querySelector("#article-form");
const titleField = document.querySelector("#title");
const contentField = document.querySelector("#content");
const submit = document.querySelector("#submit-button");
const message = document.querySelector("#message");
const path = window.location.pathname;
const editMatch = path.match(/^\/articles\/([0-9]+)\/edit$/);
const api = "/api/articles";
const articleUrl = editMatch ? api + "/" + editMatch[1] : api;

const dateFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  year: "numeric"
});

function showMessage(text, isError = false) {
  message.textContent = text;
  message.classList.toggle("error", isError);
  message.hidden = !text;
}

async function request(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Не удалось подключиться к серверу. Попробуйте ещё раз.");
  }
  if (!response.headers.get("content-type")?.includes("application/json")) {
    throw new Error("Сервер вернул неожиданный ответ.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

function renderArticle(article) {
  const entry = document.createElement("article");
  const title = document.createElement("h2");
  title.textContent = article.title;
  const date = document.createElement("time");
  date.dateTime = article.created_at.replace(" ", "T") + "Z";
  date.textContent = dateFormat.format(new Date(date.dateTime));

  const edit = document.createElement("a");
  edit.href = "/articles/" + article.id + "/edit";
  edit.textContent = "Редактировать";
  edit.setAttribute("aria-label", "Редактировать: " + article.title);

  const content = document.createElement("p");
  content.className = "article-content";
  content.textContent = article.content;
  entry.append(title, date, content, edit);
  return entry;
}

async function loadArticles() {
  showMessage("Загрузка…");
  const articles = await request(api);
  list.replaceChildren(...articles.map(renderArticle));

  const url = new URL(window.location.href);
  const saved = url.searchParams.get("saved");
  const feedback = saved === "created" ? "Статья опубликована." :
    saved === "edited" ? "Изменения сохранены." : "";
  if (feedback) {
    url.searchParams.delete("saved");
    history.replaceState(null, "", url);
  }
  showMessage(feedback || (articles.length === 0 ? "Здесь пока нет статей." : ""));
}

async function loadEditor() {
  heading.textContent = editMatch ? "Редактирование статьи" : "Новая статья";
  document.title = heading.textContent + " — Журнал";
  document.querySelector("#back-link").hidden = false;
  document.querySelector("#create-link").hidden = true;

  if (editMatch) {
    showMessage("Загрузка…");
    const article = await request(articleUrl);
    titleField.value = article.title;
    contentField.value = article.content;
    submit.textContent = "Сохранить";
    showMessage("");
  }
  form.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const title = titleField.value.trim();
  const content = contentField.value.trim();
  if (!title || !content) {
    showMessage("Заполните заголовок и текст статьи.", true);
    (title ? contentField : titleField).focus();
    return;
  }

  submit.disabled = true;
  showMessage("");
  try {
    await request(articleUrl, {
      method: editMatch ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, content })
    });
    window.location.assign("/articles?saved=" + (editMatch ? "edited" : "created"));
  } catch (error) {
    showMessage(error.message, true);
    submit.disabled = false;
  }
});

const load = path === "/articles" ? loadArticles() : loadEditor();
load.catch((error) => showMessage(error.message, true));
