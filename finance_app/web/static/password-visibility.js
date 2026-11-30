const password = document.getElementById("password");
const visibility = document.getElementById("password-visibility");

visibility.hidden = false;
visibility.addEventListener("click", () => {
  const show = password.type === "password";
  password.type = show ? "text" : "password";
  visibility.textContent = show ? "Hide" : "Show";
  visibility.setAttribute("aria-label", show ? "Hide password" : "Show password");
});
