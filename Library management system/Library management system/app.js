"use strict";

const byId = (id) => document.getElementById(id);
let toastTimer;
let searchTimer;

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

function showToast(message, isError = false) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("visible"), 3200);
}

async function request(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });
  const result = await response.json();
  if (!response.ok) {
    throw new Error(result.error || "The request could not be completed.");
  }
  return result;
}

function setRows(targetId, emptyId, markup, hasRows) {
  byId(targetId).innerHTML = markup;
  byId(emptyId).classList.toggle("hidden", hasRows);
}

async function loadBooks(search = "") {
  const query = search ? `?q=${encodeURIComponent(search)}` : "";
  const books = (await request(`/api/books${query}`)).data;
  setRows(
    "books-table",
    "books-empty",
    books.map((book) => {
      const availability = Number(book.available_copies);
      return `<tr>
        <td><span class="primary-cell">${escapeHtml(book.title)}</span>
            <span class="secondary-cell">by ${escapeHtml(book.author)} · ID ${book.book_id}</span></td>
        <td>${escapeHtml(book.isbn)}</td>
        <td><span class="availability ${availability === 0 ? "none" : ""}">${availability} / ${book.total_copies} available</span></td>
        <td><button class="icon-button" type="button" data-delete-book="${book.book_id}">Delete</button></td>
      </tr>`;
    }).join(""),
    books.length > 0,
  );
  byId("stat-books").textContent = String(books.length);
  byId("stat-copies").textContent = String(
    books.reduce((total, book) => total + Number(book.available_copies), 0),
  );
  const allBooks = search ? (await request("/api/books")).data : books;
  fillBookSelect(allBooks);
}

function fillBookSelect(books) {
  const select = byId("issue-book");
  const previous = select.value;
  const available = books.filter((book) => Number(book.available_copies) > 0);
  select.innerHTML = '<option value="">Choose a book</option>' + available.map((book) =>
    `<option value="${book.book_id}">${escapeHtml(book.title)} (${book.available_copies} available)</option>`
  ).join("");
  if (available.some((book) => String(book.book_id) === previous)) {
    select.value = previous;
  }
}

async function loadMembers() {
  const members = (await request("/api/members")).data;
  setRows(
    "members-table",
    "members-empty",
    members.map((member) => `<tr>
      <td><span class="primary-cell">${escapeHtml(member.name)}</span><span class="secondary-cell">ID ${member.member_id}</span></td>
      <td>${escapeHtml(member.email)}</td>
      <td>${escapeHtml(member.joined_date)}</td>
      <td><button class="icon-button" type="button" data-history-member="${member.member_id}">History</button></td>
    </tr>`).join(""),
    members.length > 0,
  );
  byId("stat-members").textContent = String(members.length);
  const select = byId("issue-member");
  const previous = select.value;
  select.innerHTML = '<option value="">Choose a member</option>' + members.map((member) =>
    `<option value="${member.member_id}">${escapeHtml(member.name)} · #${member.member_id}</option>`
  ).join("");
  if (members.some((member) => String(member.member_id) === previous)) {
    select.value = previous;
  }
}

async function loadLoans() {
  const loans = (await request("/api/issues")).data;
  setRows(
    "loans-table",
    "loans-empty",
    loans.map((loan) => `<tr>
      <td><span class="primary-cell">${escapeHtml(loan.book_title)}</span><span class="secondary-cell">Issue #${loan.issue_id}</span></td>
      <td>${escapeHtml(loan.member_name)}</td>
      <td>${escapeHtml(loan.issue_date)}</td>
      <td>${escapeHtml(loan.due_date)}</td>
      <td><button class="icon-button" type="button" data-return-issue="${loan.issue_id}">Return</button></td>
    </tr>`).join(""),
    loans.length > 0,
  );
  byId("stat-loans").textContent = String(loans.length);
}

async function refreshDashboard(search = "") {
  await Promise.all([loadBooks(search), loadMembers(), loadLoans()]);
}

async function showMemberHistory(memberId) {
  const results = byId("history-results");
  try {
    const history = (await request(`/api/history?member_id=${encodeURIComponent(memberId)}`)).data;
    results.innerHTML = history.length
      ? history.map((entry) => `<div class="history-row">
          <strong>${escapeHtml(entry.book_title)}</strong> · ${escapeHtml(entry.issue_date)}
          → ${escapeHtml(entry.return_date || "still on loan")} · fine ₹${Number(entry.fine_amount).toFixed(2)}
        </div>`).join("")
      : '<div class="history-row">This member has no borrowing history yet.</div>';
    results.classList.remove("hidden");
  } catch (error) {
    showToast(error.message, true);
  }
}

async function submitForm(form, path, successMessage) {
  const submitButton = form.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  try {
    const payload = Object.fromEntries(new FormData(form).entries());
    const result = await request(path, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    form.reset();
    showToast(result.message || successMessage);
    await refreshDashboard(byId("book-search").value.trim());
  } catch (error) {
    showToast(error.message, true);
  } finally {
    submitButton.disabled = false;
  }
}

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((item) => item.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((panel) => panel.classList.remove("active"));
    tab.classList.add("active");
    byId(`panel-${tab.dataset.panel}`).classList.add("active");
  });
});

byId("add-book-form").addEventListener("submit", (event) => {
  event.preventDefault();
  submitForm(event.currentTarget, "/api/books", "Book added.");
});

byId("add-member-form").addEventListener("submit", (event) => {
  event.preventDefault();
  submitForm(event.currentTarget, "/api/members", "Member registered.");
});

byId("issue-form").addEventListener("submit", (event) => {
  event.preventDefault();
  submitForm(event.currentTarget, "/api/issues", "Book checked out.");
});

byId("book-search").addEventListener("input", (event) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    loadBooks(event.currentTarget.value.trim()).catch((error) => showToast(error.message, true));
  }, 180);
});

byId("history-form").addEventListener("submit", (event) => {
  event.preventDefault();
  showMemberHistory(byId("history-member-id").value.trim());
});

document.addEventListener("click", async (event) => {
  const target = event.target;
  if (!(target instanceof HTMLElement)) return;

  const deleteBookId = target.dataset.deleteBook;
  if (deleteBookId) {
    if (!window.confirm("Delete this book and its borrowing history?")) return;
    try {
      const result = await request("/api/books/delete", {
        method: "POST",
        body: JSON.stringify({ book_id: deleteBookId }),
      });
      showToast(result.message);
      await refreshDashboard(byId("book-search").value.trim());
    } catch (error) {
      showToast(error.message, true);
    }
    return;
  }

  const memberId = target.dataset.historyMember;
  if (memberId) {
    byId("history-member-id").value = memberId;
    document.querySelector('[data-panel="members"]').click();
    showMemberHistory(memberId);
    return;
  }

  const issueId = target.dataset.returnIssue;
  if (issueId) {
    try {
      const result = await request("/api/issues/return", {
        method: "POST",
        body: JSON.stringify({ issue_id: issueId }),
      });
      showToast(result.message);
      await refreshDashboard(byId("book-search").value.trim());
    } catch (error) {
      showToast(error.message, true);
    }
  }
});

refreshDashboard().catch((error) => showToast(error.message, true));
