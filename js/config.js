// Public demo configuration.
//
// demoMode: true  -> the app runs backend/Code.js inside the browser against fictional
//                    data in localStorage. No network requests are made, and the
//                    Content-Security-Policy in index.html blocks them anyway.
// demoMode: false -> production. scriptUrl must be the Apps Script web app URL, and the
//                    CSP connect-src must allow Google (see docs/DEPLOYMENT.md).
window.KIOSK_CONFIG = {
    demoMode: true,
    scriptUrl: ''
};
