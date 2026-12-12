// ETelegram: невеликі покращення інтерфейсу
document.addEventListener("DOMContentLoaded", function () {


  document.querySelectorAll("form input, form textarea, form select").forEach(function (el) {
    var t = el.type;
    if (t === "checkbox") el.classList.add("form-check-input");
    else if (t === "radio" || t === "hidden" || t === "submit") return;
    else if (el.tagName === "SELECT") el.classList.add("form-select");
    else el.classList.add("form-control");
  });

  document.querySelectorAll(".alert").forEach(function (alertEl) {
    setTimeout(function () {
      bootstrap.Alert.getOrCreateInstance(alertEl).close();
    }, 4000);
  });


  document.querySelectorAll("textarea").forEach(function (ta) {
    var grow = function () { ta.style.height = "auto"; ta.style.height = ta.scrollHeight + "px"; };
    ta.addEventListener("input", grow);
    grow();
  });


  document.querySelectorAll("form:not(.js-like-form)").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (e.defaultPrevented) return;  
      var btn = form.querySelector("button:not([type=button])");
      if (btn) setTimeout(function () { btn.disabled = true; }, 0);
    });
  });

  // 6. Кнопка «вгору»
  var up = document.getElementById("back-to-top");
  if (up) {
    window.addEventListener("scroll", function () {
      up.classList.toggle("visible", window.scrollY > 400);
    });
    up.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: "smooth" }); });
  }
});


document.addEventListener("submit", function (e) {
  var form = e.target.closest("form.js-like-form");
  if (!form) return;
  e.preventDefault();
  var csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
  fetch(form.action, {
    method: "POST",
    headers: { "X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest" },
    credentials: "same-origin",
  })
    .then(function (r) { return r.json(); })
    .then(function (data) {
      var btn = form.querySelector(".like-btn");
      btn.querySelector(".like-icon").textContent = data.liked ? "❤️" : "🤍";
      btn.querySelector(".like-count").textContent = data.count;
      btn.classList.add("pop");
      setTimeout(function () { btn.classList.remove("pop"); }, 150);
    })
    .catch(function () { form.submit(); });  
});


document.addEventListener("click", function (e) {
  var btn = e.target.closest("[data-show-more]");
  if (!btn || btn.disabled) return;

  var target = document.querySelector(btn.dataset.target);
  var nextPage = Number(btn.dataset.page) + 1;
  var url = new URL(window.location.href); 
  url.searchParams.set("page", nextPage);

  btn.disabled = true;
  fetch(url, { headers: { "X-Requested-With": "XMLHttpRequest" }, credentials: "same-origin" })
    .then(function (response) {
      if (!response.ok) throw new Error("HTTP " + response.status);
      var hasNext = response.headers.get("X-Has-Next") === "1";
      return response.text().then(function (html) { return { html: html, hasNext: hasNext }; });
    })
    .then(function (result) {
      target.insertAdjacentHTML("beforeend", result.html);
      btn.dataset.page = nextPage;
      btn.disabled = false;
      if (!result.hasNext) btn.remove();                     
    })
    .catch(function (error) {
      console.error("Show more failed:", error);
      btn.disabled = false;
    });
});