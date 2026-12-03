// The nav, built once for every page (see shared-assets' Global.buildNav): a sidebar on a desktop, a bottom bar on a phone. The shared
// code adds Dashboard, Send feedback and the other apps to it. Add one entry per page, main destinations first (on a phone only the
// first `barItems` stay on the bottom bar, the rest sit behind More). An administrator-only page is added once
// `Global.currentUser()` says the person is one (see finances/static/nav.js).

Global.buildNav(
  [
    { href: "/", icon: "link", label: "Bookmarks", active: true },
    { icon: "refresh", label: "Refresh", onclick: () => location.reload() },
  ],
  "app-nav-mount"
);

// The signed-in person's email and a Log out link in the page header (this app signs in through the shared front door; /api/me
// says where Log out goes).
Global.mountUserBadge();
