import os
import secrets
import sqlite3

from flask import Flask, abort, jsonify, redirect, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from database import init_db, query

TEAM_CODE = os.environ.get("TEAM_CODE", "")  # type your secret team code in the last quotes

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
init_db()

LOGIN = """<meta name="viewport" content="width=device-width, initial-scale=1">
<body style="font-family:Arial;max-width:320px;margin:40px auto;padding:0 16px">
<h2>My Task Manager</h2><p style="color:#b91c1c">MESSAGE</p>
<form method="post" action="/login">
<p><input name="username" placeholder="Username" required></p>
<p><input name="password" type="password" placeholder="Password (8+ characters)" minlength="8" required></p>
<p><input name="code" placeholder="Team code (new team members)"></p>
<button name="action" value="login">Log in</button>
<button name="action" value="register">Create account</button>
</form>"""


@app.route("/login", methods=["GET", "POST"])
def login():
    message = ""
    if request.method == "POST":
        name = request.form["username"].strip()
        password = request.form["password"]
        if request.form["action"] == "register":
            team = bool(TEAM_CODE) and request.form["code"] == TEAM_CODE
            if request.form["code"] and not team:
                message = "Wrong team code."
            elif not name or len(password) < 8:
                message = "Enter a username and at least 8 characters."
            else:
                try:
                    query("INSERT INTO users (username, password, team) VALUES (?, ?, ?)",
                          (name, generate_password_hash(password), team))
                except sqlite3.IntegrityError:
                    message = "That username is taken."
        if not message:
            users = query("SELECT * FROM users WHERE username = ?", (name,))[0]
            if users and check_password_hash(users[0]["password"], password):
                session["user"] = users[0]["id"]
                return redirect("/")
            message = "Wrong username or password."
    return LOGIN.replace("MESSAGE", message)


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


def current_user():
    users = query("SELECT * FROM users WHERE id = ?", (session.get("user"),))[0]
    return users[0] if users else abort(401)


def find_task(task_id, user):
    rows = query("SELECT * FROM tasks WHERE id = ?", (task_id,))[0]
    if rows:
        t = rows[0]
        if (t["shared"] and user["team"]) or t["owner"] == user["id"] \
                or t["assignee"].lower() == user["username"].lower():
            return t
    abort(404)


@app.get("/api/tasks")
def get_tasks():
    user = current_user()
    if request.args.get("view") == "team":
        if not user["team"]:
            abort(403)
        rows = query("SELECT * FROM tasks WHERE shared = 1 ORDER BY id")[0]
    else:
        rows = query("""SELECT * FROM tasks WHERE (owner = ? AND shared = 0)
                        OR assignee = ? COLLATE NOCASE ORDER BY id""",
                     (user["id"], user["username"]))[0]
    for t in rows:
        t["done"] = bool(t["done"])
        t["mine"] = t["owner"] in (0, user["id"])
    return jsonify(user=user["username"], team=bool(user["team"]), tasks=rows)


@app.post("/api/tasks")
def add_task():
    user = current_user()
    data = request.get_json()
    shared = bool(data.get("shared")) and bool(user["team"])
    text = data["text"].strip() or abort(400)
    new_id = query("INSERT INTO tasks (text, owner, shared) VALUES (?, ?, ?)",
                   (text, user["id"], shared))[1]
    return jsonify(id=new_id, text=text, done=False, assignee="", due="", mine=True)


@app.patch("/api/tasks/<int:task_id>")
def change_task(task_id):
    find_task(task_id, current_user())
    data = request.get_json()
    for field in ("text", "done", "assignee", "due"):  # fixed list of column names
        if field in data:
            query(f"UPDATE tasks SET {field} = ? WHERE id = ?", (data[field], task_id))
    return "", 204


@app.delete("/api/tasks/<int:task_id>")
def delete_task(task_id):
    user = current_user()
    if find_task(task_id, user)["owner"] not in (0, user["id"]):
        abort(403)
    query("DELETE FROM tasks WHERE id = ?", (task_id,))
    return "", 204


@app.route("/")
def home():
    if "user" not in session:
        return redirect("/login")
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>My Task Manager</title>
    <style>
        * { box-sizing: border-box; }
        html { scroll-behavior: smooth; }
        body { margin: 0; font-family: Arial, sans-serif; background: #f1f5f9; color: #1e293b; }
        .navbar { background: #172554; color: white; padding: 20px 40px; display: flex; justify-content: space-between; align-items: center; }
        .logo { font-weight: bold; font-size: 20px; }
        .nav-links { display: flex; flex-wrap: wrap; gap: 25px; align-items: center; }
        .nav-links a { color: white; text-decoration: none; font-size: 14px; }
        .nav-links a:hover { color: #93c5fd; }
        .container { max-width: 900px; margin: 60px auto; padding: 30px; background: white; border-radius: 15px; box-shadow: 0 5px 20px #00000010; }
        h1, h2 { color: #172554; }
        .welcome { color: #64748b; }
        .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; margin-top: 25px; }
        .stat-card { background: #f8fafc; padding: 20px; border-radius: 12px; border-left: 5px solid #2563eb; }
        .stat-card h3 { color: #64748b; font-size: 15px; }
        .stat-card h2 { font-size: 30px; margin-bottom: 0; }
        .task { background: #eff6ff; padding: 20px; margin-top: 25px; border-radius: 10px; }
        form { display: flex; gap: 10px; }
        input[type=text] { flex: 1; min-width: 0; padding: 12px; border: 1px solid #cbd5e1; border-radius: 7px; font-size: 16px; }
        button { background: #2563eb; color: white; border: none; padding: 12px 18px; border-radius: 7px; cursor: pointer; }
        button:hover { background: #1d4ed8; }
        ul { list-style: none; padding: 0; }
        li { background: white; padding: 12px; margin-top: 10px; border-radius: 7px; display: flex; align-items: center; gap: 12px; }
        li input { width: 20px; height: 20px; flex-shrink: 0; }
        li span { flex: 1; overflow-wrap: anywhere; }
        li input.assignee { flex: 0 1 160px; width: 160px; height: auto; padding: 8px; }
        li.done span { text-decoration: line-through; color: #64748b; }
        li button { background: #dc2626; padding: 8px 12px; }
        li button:hover { background: #b91c1c; }
        .profile { background: #f8fafc; padding: 20px; margin-top: 25px; border-radius: 12px; border-left: 5px solid #16a34a; }
        .profile p { color: #475569; }
        li input.due { width: auto; height: auto; padding: 8px; border: 1px solid #cbd5e1; border-radius: 7px; }
        li.overdue { border: 2px solid #dc2626; }
        li.overdue input.due { border-color: #dc2626; color: #dc2626; font-weight: bold; }
        progress { width: 100%; height: 16px; accent-color: #16a34a; }
        .filters { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 15px; }
        .filters button[aria-pressed=true] { background: #172554; outline: 2px solid #93c5fd; }
        @media (max-width: 600px) {
            .navbar { flex-direction: column; gap: 15px; padding: 20px; }
            .container { margin: 20px 10px; padding: 20px; }
            .stats { grid-template-columns: 1fr; }
            li { flex-wrap: wrap; }
            li span { flex-basis: 70%; }
            li input.assignee { flex: 1; }
        }
        body.dark { background: #0f172a; color: #e2e8f0; }
        body.dark .container, body.dark .task { background: #1e293b; }
        body.dark .stat-card, body.dark .profile, body.dark li, body.dark input[type=text] { background: #334155; color: #e2e8f0; }
        body.dark li input.due { background: #334155; color: #e2e8f0; color-scheme: dark; }
        body.dark li.overdue input.due { color: #fca5a5; }
        body.dark h1, body.dark h2 { color: #bfdbfe; }
        body.dark .welcome, body.dark .stat-card h3, body.dark .profile p, body.dark li.done span { color: #cbd5e1; }
    </style>
</head>
<body>
    <nav class="navbar">
        <div class="logo">MY TASK MANAGER</div>
        <div class="nav-links">
            <a href="/">Dashboard</a>
            <a href="#tasks">My Tasks</a>
            <a href="#profile">Profile</a>
            <a href="#settings">Settings</a>
            <a href="/logout">Log out</a>
            <button type="button" id="themeButton">Dark mode</button>
        </div>
    </nav>

    <div class="container">
        <h1>Welcome to your Dashboard!</h1>
        <p class="welcome">Organize your day. Complete your goals.</p>

        <div class="stats">
            <div class="stat-card"><h3>Total Tasks</h3><h2 id="totalTasks">0</h2></div>
            <div class="stat-card"><h3>Completed</h3><h2 id="completedTasks">0</h2></div>
            <div class="stat-card"><h3>Pending</h3><h2 id="pendingTasks">0</h2></div>
        </div>

        <p id="progressText" class="welcome"></p>
        <progress id="progressBar" max="100" value="0" aria-label="Tasks completed"></progress>

        <div class="task" id="tasks">
            <h3>My Tasks</h3>
            <div class="filters">
                <button type="button" data-view="mine" aria-pressed="true">My tasks</button>
                <button type="button" data-view="team" aria-pressed="false" id="teamButton" hidden>Team list</button>
            </div><br>
            <form id="taskForm">
                <input type="text" id="taskInput" placeholder="Enter a new task..." aria-label="New task" required>
                <button type="submit">Add Task</button>
            </form>
            <div class="filters">
                <button type="button" data-filter="all" aria-pressed="true">All</button>
                <button type="button" data-filter="pending" aria-pressed="false">Pending</button>
                <button type="button" data-filter="done" aria-pressed="false">Completed</button>
            </div>

            <ul id="taskList"></ul>
            <p id="emptyMessage" class="welcome">No tasks yet. Add your first one above.</p>
            <h3 id="doneHeading">Completed tasks</h3>
            <ul id="doneList"></ul>
        </div>

        <div class="profile" id="profile">
            <h2>My Profile</h2>
            <p><strong>Name:</strong> <span id="userName"></span></p>
            <p><strong>Status:</strong> Active</p>
        </div>

        <div class="profile" id="settings">
            <h2>Settings</h2>
            <p>Task Manager settings will be available here.</p>
        </div>
    </div>

    <script>
        const form = document.getElementById("taskForm");
        const input = document.getElementById("taskInput");
        const list = document.getElementById("taskList");
        const doneList = document.getElementById("doneList");

        let tasks = [];
        let view = "mine";
        let pending = Promise.resolve();
        const views = document.querySelectorAll("[data-view]");

        function send(method, url, data) {
            const result = pending.then(async function () {
                const response = await fetch(url, {
                    method: method,
                    headers: { "Content-Type": "application/json" },
                    body: data ? JSON.stringify(data) : undefined
                });
                if (response.status === 401) location.href = "/login";
                if (!response.ok) throw new Error();
                return response.status === 204 ? null : response.json();
            });
            pending = result.catch(function () {
                alert("That did not work. Refresh the page and try again.");
            });
            return result;
        }

        function save(task) {
            send("PATCH", "/api/tasks/" + task.id, {
                text: task.text, done: task.done, assignee: task.assignee || "", due: task.due || ""
            });
        }

        async function load() {
            const data = await send("GET", "/api/tasks?view=" + view);
            tasks = data.tasks;
            document.getElementById("userName").textContent = data.user;
            document.getElementById("teamButton").hidden = !data.team;
            render();
        }

        views.forEach(function (button) {
            button.onclick = function () {
                view = button.dataset.view;
                views.forEach(function (b) { b.setAttribute("aria-pressed", b === button); });
                load();
            };
        });

        function today() {
            const d = new Date();
            const month = String(d.getMonth() + 1).padStart(2, "0");
            const day = String(d.getDate()).padStart(2, "0");
            return d.getFullYear() + "-" + month + "-" + day;
        }

        function render() {
            list.innerHTML = "";
            doneList.innerHTML = "";

            tasks.forEach(function (task, index) {
                const item = document.createElement("li");
                if (task.done) item.className = "done";

                const box = document.createElement("input");
                box.type = "checkbox";
                box.checked = task.done;
                box.setAttribute("aria-label", "Completed: " + task.text);
                box.onchange = function () {
                    task.done = box.checked;
                    save(task);
                    render();
                };

                const text = document.createElement("span");
                text.textContent = task.text;
                text.title = "Double-click to edit";
                text.ondblclick = function () {
                    const changed = prompt("Edit task:", task.text);
                    if (changed === null || changed.trim() === "") return;
                    task.text = changed.trim();
                    save(task);
                    render();
                };

                const remove = document.createElement("button");
                remove.type = "button";
                remove.textContent = "Delete";
                remove.hidden = !task.mine;
                remove.onclick = function () {
                    send("DELETE", "/api/tasks/" + task.id).then(function () {
                        tasks.splice(tasks.indexOf(task), 1);
                        render();
                    });
                };

                const person = document.createElement("input");
                person.type = "text";
                person.className = "assignee";
                person.placeholder = "Assign to...";
                person.value = task.assignee || "";
                person.setAttribute("aria-label", "Assigned to, for task: " + task.text);
                person.onchange = function () {
                    task.assignee = person.value.trim();
                    save(task);
                };

                const due = document.createElement("input");
                due.type = "date";
                due.className = "due";
                due.value = task.due || "";
                due.title = "Due date";
                due.setAttribute("aria-label", "Due date for task: " + task.text);
                function checkOverdue() {
                    item.classList.toggle("overdue", !task.done && !!task.due && task.due < today());
                }
                due.onchange = function () {
                    task.due = due.value;
                    save(task);
                    checkOverdue();
                };
                checkOverdue();

                item.append(box, text, person, due, remove);
                (task.done ? doneList : list).appendChild(item);
            });

            const done = tasks.filter(function (t) { return t.done; }).length;
            const percent = tasks.length ? Math.round(done / tasks.length * 100) : 0;
            document.getElementById("totalTasks").textContent = tasks.length;
            document.getElementById("completedTasks").textContent = done;
            document.getElementById("pendingTasks").textContent = tasks.length - done;
            document.getElementById("progressBar").value = percent;
            document.getElementById("progressText").textContent = percent + "% completed";
            document.getElementById("emptyMessage").hidden = tasks.length > 0;
        }

        form.addEventListener("submit", function (event) {
            event.preventDefault();
            const text = input.value.trim();
            if (text === "") return;
            const target = view;
            send("POST", "/api/tasks", { text: text, shared: target === "team" }).then(function (task) {
                input.value = "";
                if (view === target) tasks.push(task);
                render();
            });
        });

        const filters = document.querySelectorAll("[data-filter]");
        filters.forEach(function (button) {
            button.onclick = function () {
                const choice = button.dataset.filter;
                filters.forEach(function (b) {
                    b.setAttribute("aria-pressed", b === button);
                });
                list.hidden = choice === "done";
                doneList.hidden = choice === "pending";
                document.getElementById("doneHeading").hidden = choice === "pending";
            };
        });

        load();

        const themeButton = document.getElementById("themeButton");

        function setTheme(dark) {
            document.body.classList.toggle("dark", dark);
            themeButton.textContent = dark ? "Light mode" : "Dark mode";
        }

        themeButton.onclick = function () {
            const dark = !document.body.classList.contains("dark");
            setTheme(dark);
            try {
                localStorage.setItem("theme", dark ? "dark" : "light");
            } catch (e) {}
        };

        try {
            setTheme(localStorage.getItem("theme") === "dark");
        } catch (e) {}
    </script>
</body>
</html>
"""


if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=False)