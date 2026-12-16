/* PAN-TILT CONFIG.exe — lançador do programa instalado.
 *
 * Fica dentro de runtime\ (ao lado do python3XX.dll) e faz o mesmo que o
 * pythonw.exe: carrega o Python e roda "python -I -m commbench.ptu [args]".
 * Assim o Gerenciador de Tarefas e a barra de tarefas mostram
 * "PAN-TILT CONFIG" com o ícone do programa, e não "pythonw.exe".
 * Compilado no Linux com MinGW por build/installer_ptu/make_installer.py.
 */
#include <windows.h>
#include <stdlib.h>

#ifndef PYDLL
#define PYDLL L"python312.dll"
#endif

typedef int (*py_main_t)(int, wchar_t **);

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, PWSTR cmd, int show)
{
    (void)inst; (void)prev; (void)cmd; (void)show;
    HMODULE py = LoadLibraryExW(PYDLL, NULL, LOAD_LIBRARY_SEARCH_APPLICATION_DIR |
                                LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    if (!py) {
        MessageBoxW(NULL, L"Arquivo " PYDLL L" não encontrado ao lado do programa.\n"
                    L"Reinstale o PAN-TILT CONFIG.", L"PAN-TILT CONFIG", MB_ICONERROR);
        return 1;
    }
    py_main_t py_main = (py_main_t)GetProcAddress(py, "Py_Main");
    if (!py_main) {
        MessageBoxW(NULL, L"Python incompatível na pasta do programa.\nReinstale o PAN-TILT CONFIG.",
                    L"PAN-TILT CONFIG", MB_ICONERROR);
        return 1;
    }
    /* argv = [exe, -I, -m, commbench.ptu, argumentos do usuário...] */
    int n = __argc;
    wchar_t **argv = (wchar_t **)calloc((size_t)n + 4, sizeof(wchar_t *));
    if (!argv) return 1;
    argv[0] = __wargv[0];
    argv[1] = L"-I";
    argv[2] = L"-m";
    argv[3] = L"commbench.ptu";
    for (int i = 1; i < n; i++) argv[i + 3] = __wargv[i];
    return py_main(n + 3, argv);
}
