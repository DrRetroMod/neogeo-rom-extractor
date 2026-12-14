// Windows GUI entry point. Resolve the runtime relative to this executable.
#define UNICODE
#include <windows.h>

static WCHAR directory[32768], python[32768];

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR args, int show) {
    DWORD len = GetModuleFileNameW(NULL, directory, 32768);
    if (!len || len >= 32768) return 1;
    while (len && directory[len - 1] != L'\\') --len;
    directory[len] = 0;
    if (!len || len > 32700) return 1;
    lstrcpyW(python, directory);
    lstrcatW(python, L"runtime\\pythonw.exe");
    WCHAR command[] = L"pythonw.exe -E -s -B -X utf8 ng_ui.py";
    STARTUPINFOW info = {0};
    PROCESS_INFORMATION child = {0};
    info.cb = sizeof(info);
    if (!CreateProcessW(python, command, NULL, NULL, FALSE, 0, NULL, directory, &info, &child)) {
        MessageBoxW(NULL, L"Extract the complete ZIP to a writable folder before opening the app.",
                    L"Neo Geo Extractor", MB_OK | MB_ICONERROR);
        return 1;
    }
    CloseHandle(child.hThread);
    CloseHandle(child.hProcess);
    return 0;
}
