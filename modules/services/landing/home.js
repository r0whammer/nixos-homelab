const member = document.querySelector("#member");
document.querySelector("form").addEventListener("submit", event => {
  event.preventDefault();
  const id = member.value.toLowerCase();
  if (/^[a-z][a-z0-9]{0,19}$/.test(id)) {
    window.location.assign("https://" + id + "." + window.location.hostname + "/");
  }
});
