/* Nome Banido: o executável do Windows.
 *
 * Só acha a pasta dele, carrega o Python que veio junto em runtime\ e roda app\NomeBanido.pyw.
 * Não instala nada no sistema, não mexe no Python que você já tem e não descompacta nada escondido.
 *
 * Com --vigia ele não abre nada: fica quieto, sem carregar o Python, e a cada poucos segundos olha se o cliente do LoL abriu.
 * Abriu, ele abre o app. É o que faz o app abrir junto com o LoL. Liga e desliga em Ajustes.
 *
 * Também é ele quem troca a versão. O app baixa a nova em app.nova e pede para reabrir; aqui, antes de carregar o Python, ninguém está usando a
 * pasta app, então dá para trocar uma pela outra. A anterior fica guardada em app.velha até a nova provar que abre. Se ela não abrir, volta a anterior.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <tlhelp32.h>
#include <wchar.h>

typedef int (*Main)(int, wchar_t **);

static wchar_t home[32768], path[32768];

static const wchar_t *in_home(const wchar_t *rest) {
    _snwprintf(path, 32767, L"%ls\\%ls", home, rest);
    path[32767] = 0;
    return path;
}

static int fail(const wchar_t *text) {
    MessageBoxW(NULL, text, L"Nome Banido", MB_ICONERROR | MB_SETFOREGROUND);
    return 1;
}

/* Aberto de um jeito torto (por outro programa, com a saída redirecionada), o Windows às vezes entrega uma entrada ou saída que não vale
 * nada, e o Python se recusa a começar com ela. Sem nenhuma, ele começa. */
static void tidy(DWORD which) {
    HANDLE h = GetStdHandle(which);

    if (!h || h == INVALID_HANDLE_VALUE)
        return;
    SetLastError(NO_ERROR);
    if (GetFileType(h) == FILE_TYPE_UNKNOWN && GetLastError() != NO_ERROR)
        SetStdHandle(which, NULL);
}

/* --- atualização: tudo aqui é trocar nome de pasta -------------------------------------------------- */
static BOOL there(const wchar_t *rest) {
    return GetFileAttributesW(in_home(rest)) != INVALID_FILE_ATTRIBUTES;
}

/* O antivírus e a busca do Windows às vezes seguram uma pasta por um instante, então insiste um pouco. */
static BOOL rename_dir(const wchar_t *from, const wchar_t *to) {
    static wchar_t a[32768], b[32768];
    int n;

    wcscpy(a, in_home(from));
    wcscpy(b, in_home(to));
    for (n = 0; n < 60; n++) {
        if (MoveFileExW(a, b, 0))
            return TRUE;
        Sleep(150);
    }
    return FALSE;
}

static void wipe(const wchar_t *rest) {
    static wchar_t twice[32770];                             /* o Windows quer dois zeros no fim da lista */
    SHFILEOPSTRUCTW op;

    if (!there(rest))
        return;
    ZeroMemory(twice, sizeof twice);
    wcscpy(twice, in_home(rest));
    ZeroMemory(&op, sizeof op);
    op.wFunc = FO_DELETE;
    op.pFrom = twice;
    op.fFlags = FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI;
    SHFileOperationW(&op);
}

/* Quantas vezes a versão nova já tentou abrir. -1: nenhuma está em prova. O app apaga o arquivo assim que se vê funcionando. */
static int tries(void) {
    char c = 0;
    DWORD got = 0;
    HANDLE f = CreateFileW(in_home(L"app.prova"), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, OPEN_EXISTING, 0, NULL);

    if (f == INVALID_HANDLE_VALUE)
        return -1;
    if (!ReadFile(f, &c, 1, &got, NULL) || !got)
        c = '0';
    CloseHandle(f);
    return c >= '0' && c <= '9' ? c - '0' : 0;
}

static void mark(int n) {
    char c = (char)('0' + n);
    DWORD put;
    HANDLE f = CreateFileW(in_home(L"app.prova"), GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);

    if (f != INVALID_HANDLE_VALUE) {
        WriteFile(f, &c, 1, &put, NULL);
        CloseHandle(f);
    }
}

/* A versão nova não abriu: a anterior volta, e a que falhou fica em app.ruim para o app saber qual era e não insistir nela. */
static BOOL go_back(void) {
    DeleteFileW(in_home(L"app.prova"));
    if (!there(L"app.velha\\NomeBanido.pyw"))
        return FALSE;
    wipe(L"app.ruim");
    if (!rename_dir(L"app", L"app.ruim"))
        return FALSE;
    if (rename_dir(L"app.velha", L"app"))
        return TRUE;
    rename_dir(L"app.ruim", L"app");
    return FALSE;
}

static void renew(void) {
    int n;

    if (!there(L"app\\NomeBanido.pyw") && there(L"app.velha\\NomeBanido.pyw"))           /* faltou luz bem no meio da troca */
        rename_dir(L"app.velha", L"app");
    if (there(L"app.troca")) {
        DeleteFileW(in_home(L"app.troca"));
        if (there(L"app.nova\\NomeBanido.pyw")) {
            wipe(L"app.velha");
            if (rename_dir(L"app", L"app.velha")) {
                if (rename_dir(L"app.nova", L"app"))
                    mark(0);
                else
                    rename_dir(L"app.velha", L"app");
            }
        }
    }
    if (!there(L"app.ruim"))                                 /* se a anterior acabou de voltar, o bilhete é para ela ler */
        DeleteFileW(in_home(L"app.caiu"));
    n = tries();
    if (n > 0)                                               /* a nova já tentou uma vez e ninguém deu notícia dela */
        go_back();
    else if (!n)
        mark(1);
}

/* Espera a cópia que pediu para reabrir terminar de fechar. */
static void after(const wchar_t *pid) {
    HANDLE h = OpenProcess(SYNCHRONIZE, FALSE, (DWORD)wcstoul(pid, NULL, 10));

    if (h) {
        WaitForSingleObject(h, 30000);
        CloseHandle(h);
    }
}

/* O cliente do LoL está aberto? E o app, tirando este processo aqui? Só lê a lista de programas abertos, como o Gerenciador de Tarefas. */
static void look(BOOL *lol, BOOL *app) {
    PROCESSENTRY32W p;
    HANDLE all = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    DWORD me = GetCurrentProcessId();

    if (all == INVALID_HANDLE_VALUE)
        return;
    *lol = *app = FALSE;
    p.dwSize = sizeof p;
    if (Process32FirstW(all, &p))
        do {
            if (!_wcsicmp(p.szExeFile, L"LeagueClient.exe") || !_wcsicmp(p.szExeFile, L"LeagueClientUx.exe"))
                *lol = TRUE;
            else if (!_wcsicmp(p.szExeFile, L"NomeBanido.exe") && p.th32ProcessID != me)
                *app = TRUE;
        } while (Process32NextW(all, &p));
    CloseHandle(all);
}

static int watch(BOOL wait_next) {
    STARTUPINFOW how;
    PROCESS_INFORMATION born;
    BOOL lol = FALSE, app = FALSE, was = FALSE;
    HANDLE one = CreateMutexW(NULL, FALSE, L"Local\\NomeBanidoVigia"), bye;

    if (!one || GetLastError() == ERROR_ALREADY_EXISTS)      /* já tem um vigiando */
        return 0;
    bye = CreateEventW(NULL, TRUE, FALSE, L"Local\\NomeBanidoVigiaSai");
    if (!bye)
        return 1;
    ResetEvent(bye);
    if (wait_next)                                           /* ligado agora, com o LoL já aberto: esta vez não conta */
        look(&was, &app);
    do {
        look(&lol, &app);
        if (lol && !was && !app) {
            ZeroMemory(&how, sizeof how);
            how.cb = sizeof how;
            if (CreateProcessW(in_home(L"NomeBanido.exe"), NULL, NULL, NULL, FALSE, 0, NULL, home, &how, &born)) {
                CloseHandle(born.hThread);
                CloseHandle(born.hProcess);
            }
        }
        was = lol;                                           /* fechou o app com o LoL aberto? Só volta na próxima vez que o LoL abrir */
    } while (WaitForSingleObject(bye, 3000) == WAIT_TIMEOUT);
    return 0;
}

int WINAPI wWinMain(HINSTANCE me, HINSTANCE prev, PWSTR line, int show) {
    int argc = 0, n, code;
    BOOL whole;
    STARTUPINFOW how;
    PROCESS_INFORMATION born;
    wchar_t **given = CommandLineToArgvW(GetCommandLineW(), &argc), **argv;
    DWORD size = GetModuleFileNameW(NULL, home, 32767);
    wchar_t *cut = wcsrchr(home, L'\\');
    HMODULE py;
    Main run;

    (void)me; (void)prev; (void)line; (void)show;
    if (!size || size >= 32767 || !cut || !given)
        return fail(L"O Windows n\x00E3o disse em que pasta eu estou. Tente abrir de novo.");
    *cut = 0;
    if (argc > 1 && !wcscmp(given[1], L"--vigia"))
        return watch(argc > 2 && !wcscmp(given[2], L"--proxima"));

    /* os painéis, o som e o pedido de fechar são ajudantes: só quem abre o app inteiro mexe em versão */
    whole = argc < 2 || (wcscmp(given[1], L"--overlay") && wcscmp(given[1], L"--sound") && wcscmp(given[1], L"--quit"));
    for (n = 1; whole && n + 1 < argc; n++)
        if (!wcscmp(given[n], L"--depois"))
            after(given[n + 1]);
    if (whole)
        renew();

    tidy(STD_INPUT_HANDLE);
    tidy(STD_OUTPUT_HANDLE);
    tidy(STD_ERROR_HANDLE);

    /* só procura biblioteca na pasta runtime e no próprio Windows, nunca na pasta de onde ele foi chamado */
    SetDllDirectoryW(in_home(L"runtime"));
    py = LoadLibraryExW(in_home(L"runtime\\python313.dll"), NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    run = py ? (Main)(void *)GetProcAddress(py, "Py_Main") : NULL;
    if (!run)
        return fail(L"Falta um peda\x00E7o do Nome Banido nesta pasta.\n\nSe voc\x00EA abriu de dentro do .zip, extraia tudo primeiro. Se n\x00E3o, instale de novo.");

    argv = (wchar_t **)LocalAlloc(LPTR, sizeof(wchar_t *) * (argc + 2));
    if (!argv)
        return fail(L"O Windows ficou sem mem\x00F3ria.");
    argv[0] = given[0];
    argv[1] = _wcsdup(in_home(L"app\\NomeBanido.pyw"));
    for (n = 1; n < argc; n++)
        argv[n + 1] = given[n];
    code = run(argc + 1, argv);
    if (whole && (code || there(L"app.caiu")) && tries() >= 0 && go_back()) {     /* a versão nova caiu na abertura: abre a anterior no lugar dela */
        ZeroMemory(&how, sizeof how);
        how.cb = sizeof how;
        if (CreateProcessW(in_home(L"NomeBanido.exe"), GetCommandLineW(), NULL, NULL, FALSE, 0, NULL, home, &how, &born)) {
            CloseHandle(born.hThread);
            CloseHandle(born.hProcess);
        }
    }
    return code;
}
