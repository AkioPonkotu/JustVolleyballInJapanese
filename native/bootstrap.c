#define UNICODE
#define _UNICODE
#include <windows.h>
#include <wchar.h>
#include <wctype.h>

/* UAL calls this export outside DllMain/loader lock. No network or patching here. */
__declspec(dllexport) void InitializeASI(void) {
    static LONG once;
    if (InterlockedExchange(&once, 1)) return;
    wchar_t game[32768], tool[32768], command[65536], mutex_name[80];
    GetModuleFileNameW(NULL, game, 32768);
    wchar_t *slash = wcsrchr(game, L'\\');
    if (!slash || _wcsicmp(slash + 1, L"volleyball.exe")) return;
    *slash = 0;
    unsigned long long hash = 14695981039346656037ULL;
    for (wchar_t *p = game; *p; ++p) { hash ^= towlower(*p); hash *= 1099511628211ULL; }
    swprintf(mutex_name, 80, L"Local\\JVJA-game-%016llx", hash);
    HANDLE mutex = CreateMutexW(NULL, TRUE, mutex_name);
    if (!mutex) return;
    if (GetLastError() == ERROR_ALREADY_EXISTS) { CloseHandle(mutex); ExitProcess(0); }
    /* Intentionally retain mutex until process exit, including a skipped restart. */
    wchar_t skip[2];
    if (GetEnvironmentVariableW(L"JVJA_SKIP_ONCE", skip, 2)) {
        SetEnvironmentVariableW(L"JVJA_SKIP_ONCE", NULL); return;
    }
    swprintf(tool, 32768, L"%ls\\.jvja\\updater.exe", game);
    if (GetFileAttributesW(tool) == INVALID_FILE_ATTRIBUTES) return;
    int n = swprintf(command, 65536, L"\"%ls\" --on-launch --game-dir \"%ls\" --parent %lu --restart-command \"", tool, game, GetCurrentProcessId());
    /* Quote the original command line as one Windows argv item. */
    unsigned backslashes = 0;
    for (const wchar_t *p = GetCommandLineW(); ; ++p) {
        if (*p == L'\\') { ++backslashes; continue; }
        unsigned count = (*p == L'"' || !*p) ? backslashes * 2 : backslashes;
        if (n + count + 4 >= 65536) return;
        while (count--) command[n++] = L'\\';
        backslashes = 0;
        if (!*p) break;
        if (*p == L'"') command[n++] = L'\\';
        command[n++] = *p;
    }
    command[n++] = L'"'; command[n] = 0;
    STARTUPINFOW si = { sizeof(si) };
    PROCESS_INFORMATION pi = {0};
    if (!CreateProcessW(tool, command, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, game, &si, &pi)) return;
    DWORD code = 0;
    if (WaitForSingleObject(pi.hProcess, 180000) == WAIT_OBJECT_0) GetExitCodeProcess(pi.hProcess, &code);
    else { TerminateProcess(pi.hProcess, 1); WaitForSingleObject(pi.hProcess, 5000); }
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    if (code == 42) ExitProcess(0); /* Helper waits for this process and mutex to disappear. */
}

BOOL WINAPI DllMain(HINSTANCE module, DWORD reason, LPVOID reserved) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(module);
    return TRUE;
}
