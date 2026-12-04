# Crée (ou met à jour) les raccourcis Flow Local avec la même identité que l'app (Viisp.FlowLocal),
# pour que Windows regroupe le bouton épinglé et la fenêtre en cours sous une seule icône.
param([string[]]$Extra = @())

$root = Split-Path -Parent $PSScriptRoot
$aumid = "Viisp.FlowLocal"

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

public static class ShortcutAumid {
    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct PropertyKey { public Guid fmtid; public uint pid; }

    [StructLayout(LayoutKind.Explicit, Size = 24)]
    struct PropVariant { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr ptr; }

    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        [PreserveSig] int GetCount(out uint count);
        [PreserveSig] int GetAt(uint i, out PropertyKey key);
        [PreserveSig] int GetValue(ref PropertyKey key, out PropVariant v);
        [PreserveSig] int SetValue(ref PropertyKey key, ref PropVariant v);
        [PreserveSig] int Commit();
    }

    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    class ShellLink { }

    [DllImport("ole32.dll")] static extern int PropVariantClear(ref PropVariant pv);

    public static void Set(string path, string aumid) {
        object link = new ShellLink();
        var file = (IPersistFile)link;
        file.Load(path, 2);
        var store = (IPropertyStore)link;
        var key = new PropertyKey { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
        var pv = new PropVariant { vt = 31, ptr = Marshal.StringToCoTaskMemUni(aumid) };
        Marshal.ThrowExceptionForHR(store.SetValue(ref key, ref pv));
        Marshal.ThrowExceptionForHR(store.Commit());
        PropVariantClear(ref pv);
        file.Save(path, true);
    }
}
"@

$ws = New-Object -ComObject WScript.Shell
$targets = @(
    "$([Environment]::GetFolderPath('Desktop'))\Flow Local.lnk",
    "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Flow Local.lnk"
) + $Extra

foreach ($path in $targets) {
    $new = -not (Test-Path $path)
    if ($new) {
        $l = $ws.CreateShortcut($path)
        $l.TargetPath = "$env:WINDIR\System32\wscript.exe"
        $l.Arguments = "`"$root\lancer.vbs`""
        $l.WorkingDirectory = $root
        $l.IconLocation = "$root\assets\icon.ico,0"
        $l.Description = "Flow Local - dictée vocale locale"
        $l.Save()
    }
    [ShortcutAumid]::Set($path, $aumid)
    "$path : identité $aumid" + $(if ($new) { " (créé)" } else { " (mis à jour)" })
}
