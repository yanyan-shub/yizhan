$ErrorActionPreference = "Stop"
$PROTO = "yizhan/1"

$utf8 = New-Object System.Text.UTF8Encoding($false)
$stdin = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), $utf8)
$stdout = New-Object System.IO.StreamWriter([Console]::OpenStandardOutput(), $utf8)
$stdout.AutoFlush = $true

function Send-Json($obj) {
    $stdout.WriteLine(($obj | ConvertTo-Json -Compress -Depth 20))
}

while ($null -ne ($line = $stdin.ReadLine())) {
    $line = $line.Trim()
    if ($line -eq "") { continue }
    $id = $null
    try {
        $req = $line | ConvertFrom-Json
        $id = $req.id
        if ($null -ne $req.proto -and [string]$req.proto -ne $PROTO) {
            throw "协议版本不符: $($req.proto)"
        }
        $op = [string]$req.op
        if ($op -eq "hello") {
            $result = @{
                hello = "world"
                lang = "powershell"
                version = $PSVersionTable.PSVersion.ToString()
                edition = [string]$PSVersionTable.PSEdition
            }
        } elseif ($op -eq "bye") {
            $result = @{ bye = $true }
        } elseif ($op -eq "call") {
            $method = [string]$req.method
            $params = $req.params
            if ($method -eq "echo") {
                $result = $params
            } elseif ($method -eq "add") {
                $sum = [double]$params.a + [double]$params.b
                if ($sum -eq [math]::Floor($sum)) { $sum = [long]$sum }
                $result = @{ sum = $sum }
            } elseif ($method -eq "sleep") {
                Start-Sleep -Milliseconds ([int]([double]$params.seconds * 1000))
                $result = @{ slept = $params.seconds }
            } elseif ($method -eq "fail") {
                throw "bridge 故意失败：用来验证错误通道"
            } elseif ($method -eq "crash") {
                exit 3
            } else {
                throw "未知方法: $method"
            }
        } else {
            throw "未知 op: $op"
        }
        Send-Json @{ proto = $PROTO; id = $id; ok = $true; result = $result }
    } catch {
        $message = $_.Exception.Message
        Send-Json @{ proto = $PROTO; id = $id; ok = $false; error = @{ kind = "Error"; message = $message } }
    }
}
