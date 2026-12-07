import sys, xbmc, json
# Run each argument as a Kodi builtin (test harness only).
for cmd in sys.argv[1:]:
    xbmc.log("ddhelper: " + cmd, xbmc.LOGINFO)
    xbmc.executebuiltin(cmd)
