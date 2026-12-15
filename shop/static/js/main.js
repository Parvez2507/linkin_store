// Plain JavaScript. The shop still works if this file fails to load.

// 1. Ask "are you sure?" before deleting or cancelling
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

// 1b. Staff form: the "new brand" box appears only when "+ New brand" is chosen
const brandList = document.getElementById("brand_id");
const newBrand = document.getElementById("new_brand");
if (brandList && newBrand) {
  const box = newBrand.closest(".field");
  const update = () => { box.hidden = brandList.value !== "0"; };
  brandList.addEventListener("change", update);
  update();
}

// Show a short message at the top of the page
function showMessage(text, kind) {
  const note = document.createElement("p");
  note.className = "flash " + kind;
  note.textContent = text; // textContent never runs HTML, so it is safe from XSS
  document.getElementById("messages").replaceChildren(note);
  note.scrollIntoView({ block: "nearest" });
}

// 2. Add to cart without reloading the page, using our JSON API
async function addToCart(productId) {
  const token = document.querySelector('meta[name="csrf-token"]').content;
  try {
    const response = await fetch(`/api/cart/${productId}`, {
      method: "POST",
      headers: { "X-CSRFToken": token },
    });
    const data = await response.json();
    if (!response.ok) {
      showMessage(data.error, "error");
      return;
    }
    document.getElementById("cart-count").textContent = data.count;
    showMessage("Added to your cart.", "success");
  } catch (error) {
    showMessage("Could not reach the shop. Please try again.", "error");
  }
}

document.querySelectorAll("form[data-add-to-cart]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    addToCart(form.dataset.addToCart);
  });
});

// 3. Client-side validation: check the form in the browser BEFORE sending it.
// This only saves the user a trip to the server. The server checks everything again,
// because anyone can switch JavaScript off or send requests without our page.
function digitsOnly(text) { return text.replace(/\D/g, ""); }

// Our own rules, on top of the ones in the HTML (required, minlength, maxlength, type=email)
function customRule(input) {
  const value = input.value;
  if (input.required && value.trim() === "" && input.type !== "file") return "Please fill in this field.";
  if (input.id === "confirm") {
    const password = document.getElementById("password");
    if (password && value !== password.value) return "Passwords do not match.";
  }
  if (input.id === "phone" && value && !/^\+?[0-9 ()-]{7,20}$/.test(value)) return input.dataset.hint;
  if (input.id === "card_number" && value && digitsOnly(value).length !== 16) return input.dataset.hint;
  if (input.type === "file" && input.files.length) {
    const file = input.files[0];
    if (file.size > 5 * 1024 * 1024) return "The photo is bigger than 5 MB.";
    if (!/\.(jpe?g|png|webp)$/i.test(file.name)) return "Only JPG, PNG or WEBP photos.";
  }
  return "";
}

// Turn the browser's technical reason into a plain sentence
function problemWith(input) {
  const custom = customRule(input);
  if (custom) return custom;
  const v = input.validity;
  if (v.valueMissing) return "Please fill in this field.";
  if (v.typeMismatch) return "Enter a valid email, like name@example.com.";
  if (v.tooShort) return `Use at least ${input.minLength} characters (now ${input.value.length}).`;
  if (v.tooLong) return `Use at most ${input.maxLength} characters.`;
  if (v.rangeUnderflow) return `The smallest allowed value is ${input.min}.`;
  if (v.rangeOverflow) return `The largest allowed value is ${input.max}.`;
  if (v.badInput) return "Enter a number.";
  return "";
}

function showProblem(input, text) {
  const holder = input.closest(".field") || input.parentElement;
  let note = holder.querySelector("[data-js-error]");
  if (text && !note) {
    note = document.createElement("p");
    note.className = "error-text";
    note.dataset.jsError = "";
    holder.appendChild(note);
  }
  if (note) text ? (note.textContent = text) : note.remove();
  input.setAttribute("aria-invalid", text ? "true" : "false");
}

document.querySelectorAll("form").forEach((form) => {
  const inputs = [...form.querySelectorAll(".field input, .field textarea, .field select")]
    .filter((input) => input.type !== "hidden");
  if (inputs.length === 0) return;

  inputs.forEach((input) => {
    input.addEventListener("blur", () => showProblem(input, problemWith(input)));
    input.addEventListener("input", () => {
      if (input.getAttribute("aria-invalid") === "true") showProblem(input, problemWith(input));
    });
  });

  form.noValidate = true;  // we show the messages ourselves (works with JavaScript only)
  form.addEventListener("submit", (event) => {
    let first = null;
    inputs.forEach((input) => {
      if (input.closest("[hidden]")) return;  // e.g. the new-brand box while it is hidden
      const text = problemWith(input);
      showProblem(input, text);
      if (text && !first) first = input;
    });
    if (first) {
      event.preventDefault();
      first.focus();
    }
  });
});
