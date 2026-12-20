import { api, setAccessToken } from "../api.js";
import { icon } from "../icons.js";
import { applyTheme, state } from "../state.js";
import { esc, toast } from "../ui.js";

function authShell(title, subtitle, formHtml) {
  return `
    <div class="auth-grid">
      <div class="auth-brand">
        <div class="auth-logo">
          <div class="brand-mark">${icon("layers", 20)}</div>
          <div>
            <div style="font-size:18px;font-weight:700;letter-spacing:-0.02em">TaskFlow</div>
            <div style="font-size:12px;color:rgba(224,231,255,0.75)">Team Workspace &amp; Project Platform</div>
          </div>
        </div>
        <div class="auth-hero">
          <h1>Ship projects with clarity, momentum, and accountability.</h1>
          <p>Organize teams, plan milestones, collaborate on drag-and-drop Kanban boards, and track real-time PostgreSQL analytics from one centralized workspace.</p>
          <div class="auth-features">
            <div class="auth-feature">
              <div class="auth-feature-icon">${icon("sparkle", 15)}</div>
              <span>Drag-and-drop Kanban boards with persistent ordering</span>
            </div>
            <div class="auth-feature">
              <div class="auth-feature-icon">${icon("analytics", 15)}</div>
              <span>Live SQL analytics, deadlines &amp; team workload</span>
            </div>
            <div class="auth-feature">
              <div class="auth-feature-icon">${icon("shield", 15)}</div>
              <span>Strict role-based access control &amp; private projects</span>
            </div>
          </div>
        </div>
        <div style="font-size:12px;color:rgba(224,231,255,0.6)">TaskFlow Platform • Secure Workspace Collaboration</div>
      </div>

      <div class="auth-panel">
        <div class="auth-card">
          <h2>${esc(title)}</h2>
          <p class="auth-card-sub">${esc(subtitle)}</p>
          ${formHtml}
        </div>
      </div>
    </div>
  `;
}

export function renderLoginPage(root) {
  root.innerHTML = authShell(
    "Sign in to TaskFlow",
    "Enter your workspace credentials to continue.",
    `
      <form id="login-form" class="form-stack" novalidate>
        <div id="auth-err" class="form-alert" style="display:none"></div>
        <div class="field">
          <label class="field-label" for="login-email">Work email</label>
          <input class="input" id="login-email" name="email" type="email" autocomplete="email" placeholder="name@company.com" required />
        </div>
        <div class="field">
          <div class="row-between">
            <label class="field-label" for="login-password">Password</label>
            <a href="/forgot-password" data-link style="font-size:12px;font-weight:500">Forgot password?</a>
          </div>
          <input class="input" id="login-password" name="password" type="password" autocomplete="current-password" placeholder="••••••••" required />
        </div>
        <button type="submit" class="btn btn-primary btn-block" id="login-submit">Sign in</button>
      </form>
      <div class="auth-footer">
        Don't have an account? <a href="/register" data-link style="font-weight:600">Create an account</a>
      </div>
    `
  );

  const form = root.querySelector("#login-form");
  const errBox = root.querySelector("#auth-err");
  const btn = root.querySelector("#login-submit");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errBox.style.display = "none";
    const email = form.email.value.trim();
    const password = form.password.value;
    if (!email || !password) {
      errBox.textContent = "Email and password are required.";
      errBox.style.display = "block";
      return;
    }
    btn.disabled = true;
    btn.textContent = "Signing in...";
    try {
      const res = await api.login({ email, password });
      setAccessToken(res.data.access_token);
      state.user = res.data.user;
      if (state.user?.preferences?.theme) applyTheme(state.user.preferences.theme);
      toast(`Welcome back, ${state.user.full_name}!`, "success");
      state.navigate("/dashboard", { replace: true });
    } catch (err) {
      errBox.textContent = err.message || "Invalid email or password.";
      errBox.style.display = "block";
      btn.disabled = false;
      btn.textContent = "Sign in";
    }
  });
}

export function renderRegisterPage(root) {
  root.innerHTML = authShell(
    "Create your account",
    "Join your TaskFlow workspace to collaborate with your team.",
    `
      <form id="register-form" class="form-stack" novalidate>
        <div id="auth-err" class="form-alert" style="display:none"></div>
        <div class="field">
          <label class="field-label" for="reg-name">Full name</label>
          <input class="input" id="reg-name" name="full_name" placeholder="Yassin Osama" required />
        </div>
        <div class="field">
          <label class="field-label" for="reg-email">Work email</label>
          <input class="input" id="reg-email" name="email" type="email" autocomplete="email" placeholder="name@company.com" required />
        </div>
        <div class="field">
          <label class="field-label" for="reg-pw">Password</label>
          <input class="input" id="reg-pw" name="password" type="password" autocomplete="new-password" placeholder="Min 8 chars, include letter & number" required />
        </div>
        <div class="field">
          <label class="field-label" for="reg-pw2">Confirm password</label>
          <input class="input" id="reg-pw2" name="confirm" type="password" autocomplete="new-password" placeholder="Repeat password" required />
        </div>
        <button type="submit" class="btn btn-primary btn-block" id="reg-submit">Create account</button>
      </form>
      <div class="auth-footer">
        Already have an account? <a href="/login" data-link style="font-weight:600">Sign in</a>
      </div>
    `
  );

  const form = root.querySelector("#register-form");
  const errBox = root.querySelector("#auth-err");
  const btn = root.querySelector("#reg-submit");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errBox.style.display = "none";
    const full_name = form.full_name.value.trim();
    const email = form.email.value.trim();
    const password = form.password.value;
    const confirm = form.confirm.value;

    if (full_name.length < 2) return showErr("Full name must be at least 2 characters.");
    if (!email.includes("@")) return showErr("Enter a valid email address.");
    if (password.length < 8 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
      return showErr("Password must be at least 8 characters and include a letter and a number.");
    }
    if (password !== confirm) return showErr("Passwords do not match.");

    btn.disabled = true;
    btn.textContent = "Creating account...";
    try {
      const res = await api.register({ full_name, email, password });
      setAccessToken(res.data.access_token);
      state.user = res.data.user;
      toast("Account created! Welcome to TaskFlow.", "success");
      state.navigate("/dashboard", { replace: true });
    } catch (err) {
      showErr(err.message || "Could not create account.");
      btn.disabled = false;
      btn.textContent = "Create account";
    }

    function showErr(msg) {
      errBox.textContent = msg;
      errBox.style.display = "block";
    }
  });
}

export function renderForgotPasswordPage(root) {
  root.innerHTML = authShell(
    "Forgot password",
    "Enter your email and we will send a password reset link.",
    `
      <form id="forgot-form" class="form-stack" novalidate>
        <div id="forgot-msg" style="display:none"></div>
        <div class="field">
          <label class="field-label" for="fp-email">Work email</label>
          <input class="input" id="fp-email" name="email" type="email" placeholder="name@company.com" required />
        </div>
        <button type="submit" class="btn btn-primary btn-block" id="fp-submit">Send reset link</button>
      </form>
      <div class="auth-footer">
        <a href="/reset-password" data-link>Have a reset token?</a> •
        <a href="/login" data-link style="font-weight:600">Back to sign in</a>
      </div>
    `
  );

  const form = root.querySelector("#forgot-form");
  const msg = root.querySelector("#forgot-msg");
  const btn = root.querySelector("#fp-submit");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = form.email.value.trim();
    if (!email.includes("@")) {
      msg.className = "form-alert";
      msg.textContent = "Enter a valid email address.";
      msg.style.display = "block";
      return;
    }
    btn.disabled = true;
    btn.textContent = "Sending...";
    try {
      const res = await api.forgotPassword(email);
      msg.className = "form-alert form-alert-success";
      msg.textContent = res.data.message;
      msg.style.display = "block";
    } catch (err) {
      msg.className = "form-alert";
      msg.textContent = err.message || "Request failed.";
      msg.style.display = "block";
    } finally {
      btn.disabled = false;
      btn.textContent = "Send reset link";
    }
  });
}

export function renderResetPasswordPage(root) {
  const tokenParam = new URLSearchParams(window.location.search).get("token") || "";
  root.innerHTML = authShell(
    "Set a new password",
    "Use your reset token to choose a new secure password.",
    `
      <form id="reset-form" class="form-stack" novalidate>
        <div id="reset-err" class="form-alert" style="display:none"></div>
        <div class="field">
          <label class="field-label" for="rp-token">Reset token</label>
          <input class="input" id="rp-token" name="token" value="${esc(tokenParam)}" placeholder="Paste reset token" required />
        </div>
        <div class="field">
          <label class="field-label" for="rp-pw">New password</label>
          <input class="input" id="rp-pw" name="new_password" type="password" placeholder="Min 8 chars, letter & number" required />
        </div>
        <div class="field">
          <label class="field-label" for="rp-pw2">Confirm new password</label>
          <input class="input" id="rp-pw2" name="confirm" type="password" placeholder="Repeat password" required />
        </div>
        <button type="submit" class="btn btn-primary btn-block" id="rp-submit">Reset password</button>
      </form>
      <div class="auth-footer">
        <a href="/login" data-link style="font-weight:600">Back to sign in</a>
      </div>
    `
  );

  const form = root.querySelector("#reset-form");
  const errBox = root.querySelector("#reset-err");
  const btn = root.querySelector("#rp-submit");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errBox.style.display = "none";
    const token = form.token.value.trim();
    const new_password = form.new_password.value;
    if (token.length < 16) return fail("Reset token is invalid.");
    if (new_password !== form.confirm.value) return fail("Passwords do not match.");

    btn.disabled = true;
    btn.textContent = "Resetting...";
    try {
      await api.resetPassword({ token, new_password });
      toast("Password reset successfully! Please sign in.", "success");
      state.navigate("/login", { replace: true });
    } catch (err) {
      fail(err.message || "Invalid or expired reset token.");
      btn.disabled = false;
      btn.textContent = "Reset password";
    }
    function fail(m) {
      errBox.textContent = m;
      errBox.style.display = "block";
    }
  });
}
