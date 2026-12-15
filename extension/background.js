const APP = "https://quadagent.vercel.app";

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "quadagent-verify",
    title: "Verify with QuadAgent",
    contexts: ["selection"],
  });
});

chrome.contextMenus.onClicked.addListener((info) => {
  if (info.menuItemId === "quadagent-verify" && info.selectionText) {
    const claim = encodeURIComponent(info.selectionText.trim().slice(0, 500));
    chrome.tabs.create({ url: `${APP}/?verify=${claim}` });
  }
});

chrome.action.onClicked.addListener(() => {
  chrome.tabs.create({ url: APP });
});
