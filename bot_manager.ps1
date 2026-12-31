param([switch]$StatusOnly)

$ErrorActionPreference = 'Stop'
$projectDir = $PSScriptRoot
$pythonPath = [IO.Path]::GetFullPath((Join-Path $projectDir '.venv\Scripts\python.exe'))
$botPath = [IO.Path]::GetFullPath((Join-Path $projectDir 'bot.py'))

function Get-BotProcesses {
    $processes = @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'")
    $botArgument = '(?i)(?:^|\s)"?(?:[^"\r\n]*[\\/])?bot\.py"?\s*$'
    $parents = @($processes | Where-Object {
        $_.ExecutablePath -and
        [string]::Equals($_.ExecutablePath, $pythonPath, [StringComparison]::OrdinalIgnoreCase) -and
        $_.CommandLine -and $_.CommandLine -match $botArgument
    })
    $children = foreach ($parent in $parents) {
        $processes | Where-Object {
            $_.ParentProcessId -eq $parent.ProcessId -and $_.CommandLine -eq $parent.CommandLine
        }
    }
    return @($children) + @($parents)
}

function Start-Bot {
    if (@(Get-BotProcesses).Count -gt 0) {
        Write-Host 'Бот уже запущен.'
        return
    }
    if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) { throw 'Виртуальное окружение .venv не найдено.' }
    if (-not (Test-Path -LiteralPath $botPath -PathType Leaf)) { throw 'Файл bot.py не найден.' }
    Start-Process -FilePath $pythonPath -ArgumentList ('"{0}"' -f $botPath) -WorkingDirectory $projectDir -WindowStyle Hidden
    Start-Sleep -Seconds 1
    if (@(Get-BotProcesses).Count -gt 0) {
        Write-Host 'Процесс бота запущен. Проверить подключение можно командой /hello.'
    } else {
        Write-Host 'Процесс завершился после запуска. Проверьте папку logs.'
    }
}

function Stop-Bot {
    $targets = @(Get-BotProcesses)
    if ($targets.Count -eq 0) {
        Write-Host 'Бот не запущен.'
        return
    }
    # Children are listed first, followed by their virtual-environment launchers.
    foreach ($process in $targets) {
        if (Get-Process -Id $process.ProcessId -ErrorAction SilentlyContinue) {
            Stop-Process -Id $process.ProcessId -Force -ErrorAction Stop
        }
    }
    foreach ($process in $targets) {
        $running = Get-Process -Id $process.ProcessId -ErrorAction SilentlyContinue
        if ($running) {
            $running.WaitForExit(5000) | Out-Null
            if (-not $running.HasExited) { throw 'Не удалось остановить процесс бота.' }
        }
    }
    Write-Host 'Бот остановлен.'
}

if ($StatusOnly) {
    if (@(Get-BotProcesses).Count -gt 0) { Write-Output 'running' } else { Write-Output 'stopped' }
    return
}

while ($true) {
    Write-Host ''
    Write-Host '=== Управление ботом ==='
    try {
        if (@(Get-BotProcesses).Count -gt 0) { Write-Host 'Статус: процесс работает' -ForegroundColor Green }
        else { Write-Host 'Статус: не запущен' -ForegroundColor Yellow }
    } catch {
        Write-Host ("Не удалось проверить статус: {0}" -f $_.Exception.Message) -ForegroundColor Red
    }
    Write-Host '1. Запустить'
    Write-Host '2. Перезапустить'
    Write-Host '3. Остановить'
    Write-Host '0. Выйти из меню'
    $choice = Read-Host 'Выберите действие'
    try {
        switch ($choice) {
            '1' { Start-Bot }
            '2' { Stop-Bot; Start-Bot }
            '3' { Stop-Bot }
            '0' { return }
            default { Write-Host 'Неизвестная команда.' }
        }
    } catch {
        Write-Host ("Ошибка: {0}" -f $_.Exception.Message) -ForegroundColor Red
    }
}
