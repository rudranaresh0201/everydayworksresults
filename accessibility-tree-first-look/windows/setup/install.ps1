Start-Transcript C:\Users\Rudra\ax-src\install-log.txt
msiexec /i C:\Users\Rudra\Downloads\LibreOffice_26.8.1.msi /qn /norestart
"msi exit $LASTEXITCODE"
winget install --id Microsoft.VisualStudio.2022.BuildTools -e --accept-package-agreements --accept-source-agreements --override "--quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
"winget exit $LASTEXITCODE"
"DONE"
