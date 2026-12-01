const URLs = {
  "login"           : "/auth/login",
  "signUp"          : "/auth/signup",
  "logout"          : "/auth/logout",
  "me"              : "/auth/me",
  "twoFactorSetup"  : "/auth/2fa/setup",
  "twoFactorVerify" : "/auth/2fa/verify",

  "projects"        : "/projects",
  "joinProject"     : "/projects/join",
  "getUserProjects" : "/projects/mine",
  "leaveProject"    : "/projects/leave",

  "hardware"        : "/hardware",
  "checkOut"        : "/hardware/check-out",
  "checkIn"         : "/hardware/check-in",

  "myHardware"      : "/dashboard/my-hardware",
  "getHardwareQr"  : "/hardware/{hardwareId}/qr"
};

export default URLs;
