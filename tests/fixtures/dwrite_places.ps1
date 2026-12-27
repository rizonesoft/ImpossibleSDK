# The glyphs that DirectWrite chooses for each line of a file and where it puts them: glyph, advance, offset along the line, offset up, in units of the font.
param([string]$FontPath, [string]$BatchPath, [float]$EmSize, [switch]$LegacyKern, [switch]$RightToLeft)
$code = @"
using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public static class DwGposProbe {
    [StructLayout(LayoutKind.Sequential)]
    public struct DWRITE_SCRIPT_ANALYSIS { public ushort script; public uint shapes; }
    [StructLayout(LayoutKind.Sequential)]
    public struct DWRITE_GLYPH_OFFSET { public float advanceOffset; public float ascenderOffset; }
    [StructLayout(LayoutKind.Sequential)]
    public struct DWRITE_FONT_FEATURE { public uint nameTag; public uint parameter; }
    [StructLayout(LayoutKind.Sequential)]
    public struct DWRITE_TYPOGRAPHIC_FEATURES { public IntPtr features; public uint featureCount; }

    [ComImport, Guid("b859ee5a-d838-4b5b-a2e8-1adc7d93db48"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IDWriteFactory {
        [PreserveSig] int GetSystemFontCollection(out IntPtr a, [MarshalAs(UnmanagedType.Bool)] bool b);
        [PreserveSig] int CreateCustomFontCollection(IntPtr a, IntPtr b, uint c, out IntPtr d);
        [PreserveSig] int RegisterFontCollectionLoader(IntPtr a);
        [PreserveSig] int UnregisterFontCollectionLoader(IntPtr a);
        [PreserveSig] int CreateFontFileReference([MarshalAs(UnmanagedType.LPWStr)] string filePath, IntPtr lastWriteTime, out IntPtr fontFile);
        [PreserveSig] int CreateCustomFontFileReference(IntPtr a, uint b, IntPtr c, out IntPtr d);
        [PreserveSig] int CreateFontFace(int fontFaceType, uint numberOfFiles, [In, MarshalAs(UnmanagedType.LPArray)] IntPtr[] fontFiles, uint faceIndex, int fontFaceSimulationFlags, out IntPtr fontFace);
        [PreserveSig] int CreateRenderingParams(out IntPtr a);
        [PreserveSig] int CreateMonitorRenderingParams(IntPtr a, out IntPtr b);
        [PreserveSig] int CreateCustomRenderingParams(float a, float b, float c, int d, int e, out IntPtr f);
        [PreserveSig] int RegisterFontFileLoader(IntPtr a);
        [PreserveSig] int UnregisterFontFileLoader(IntPtr a);
        [PreserveSig] int CreateTextFormat([MarshalAs(UnmanagedType.LPWStr)] string a, IntPtr b, int c, int d, int e, float f, [MarshalAs(UnmanagedType.LPWStr)] string g, out IntPtr h);
        [PreserveSig] int CreateTypography(out IntPtr a);
        [PreserveSig] int GetGdiInterop(out IntPtr a);
        [PreserveSig] int CreateTextLayout([MarshalAs(UnmanagedType.LPWStr)] string a, uint b, IntPtr c, float d, float e, out IntPtr f);
        [PreserveSig] int CreateGdiCompatibleTextLayout([MarshalAs(UnmanagedType.LPWStr)] string a, uint b, IntPtr c, float d, float e, float f, IntPtr g, [MarshalAs(UnmanagedType.Bool)] bool h, out IntPtr i);
        [PreserveSig] int CreateEllipsisTrimmingSign(IntPtr a, out IntPtr b);
        [PreserveSig] int CreateTextAnalyzer(out IDWriteTextAnalyzer textAnalyzer);
    }

    [ComImport, Guid("688e1a58-5094-47c8-adc8-fbcea60ae92b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IDWriteTextAnalysisSource {
        [PreserveSig] int GetTextAtPosition(uint textPosition, out IntPtr textString, out uint textLength);
        [PreserveSig] int GetTextBeforePosition(uint textPosition, out IntPtr textString, out uint textLength);
        [PreserveSig] int GetParagraphReadingDirection();
        [PreserveSig] int GetLocaleName(uint textPosition, out uint textLength, out IntPtr localeName);
        [PreserveSig] int GetNumberSubstitution(uint textPosition, out uint textLength, out IntPtr numberSubstitution);
    }

    [ComImport, Guid("5810cd44-0ca0-4701-b3fa-bec5182ae4f6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IDWriteTextAnalysisSink {
        [PreserveSig] int SetScriptAnalysis(uint textPosition, uint textLength, ref DWRITE_SCRIPT_ANALYSIS scriptAnalysis);
        [PreserveSig] int SetLineBreakpoints(uint textPosition, uint textLength, IntPtr lineBreakpoints);
        [PreserveSig] int SetBidiLevel(uint textPosition, uint textLength, byte explicitLevel, byte resolvedLevel);
        [PreserveSig] int SetNumberSubstitution(uint textPosition, uint textLength, IntPtr numberSubstitution);
    }

    [ComImport, Guid("b7e6163e-7f46-43b4-84b3-e4e6249c365d"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IDWriteTextAnalyzer {
        [PreserveSig] int AnalyzeScript(IDWriteTextAnalysisSource s, uint p, uint l, IDWriteTextAnalysisSink k);
        [PreserveSig] int AnalyzeBidi(IDWriteTextAnalysisSource s, uint p, uint l, IDWriteTextAnalysisSink k);
        [PreserveSig] int AnalyzeNumberSubstitution(IDWriteTextAnalysisSource s, uint p, uint l, IDWriteTextAnalysisSink k);
        [PreserveSig] int AnalyzeLineBreakpoints(IDWriteTextAnalysisSource s, uint p, uint l, IDWriteTextAnalysisSink k);
        [PreserveSig] int GetGlyphs(
            [MarshalAs(UnmanagedType.LPWStr)] string textString, uint textLength,
            IntPtr fontFace, [MarshalAs(UnmanagedType.Bool)] bool isSideways,
            [MarshalAs(UnmanagedType.Bool)] bool isRightToLeft,
            ref DWRITE_SCRIPT_ANALYSIS scriptAnalysis,
            [MarshalAs(UnmanagedType.LPWStr)] string localeName,
            IntPtr numberSubstitution,
            IntPtr features, IntPtr featureRangeLengths, uint featureRanges,
            uint maxGlyphCount,
            [Out, MarshalAs(UnmanagedType.LPArray)] ushort[] clusterMap,
            [Out, MarshalAs(UnmanagedType.LPArray)] ushort[] textProps,
            [Out, MarshalAs(UnmanagedType.LPArray)] ushort[] glyphIndices,
            [Out, MarshalAs(UnmanagedType.LPArray)] ushort[] glyphProps,
            out uint actualGlyphCount);
        [PreserveSig] int GetGlyphPlacements(
            [MarshalAs(UnmanagedType.LPWStr)] string textString,
            [In, MarshalAs(UnmanagedType.LPArray)] ushort[] clusterMap,
            [In, MarshalAs(UnmanagedType.LPArray)] ushort[] textProps,
            uint textLength,
            [In, MarshalAs(UnmanagedType.LPArray)] ushort[] glyphIndices,
            [In, MarshalAs(UnmanagedType.LPArray)] ushort[] glyphProps,
            uint glyphCount,
            IntPtr fontFace, float fontEmSize,
            [MarshalAs(UnmanagedType.Bool)] bool isSideways,
            [MarshalAs(UnmanagedType.Bool)] bool isRightToLeft,
            ref DWRITE_SCRIPT_ANALYSIS scriptAnalysis,
            [MarshalAs(UnmanagedType.LPWStr)] string localeName,
            [In, MarshalAs(UnmanagedType.LPArray)] IntPtr[] features,
            [In, MarshalAs(UnmanagedType.LPArray)] uint[] featureRangeLengths,
            uint featureRanges,
            [Out, MarshalAs(UnmanagedType.LPArray)] float[] glyphAdvances,
            [Out, MarshalAs(UnmanagedType.LPArray)] DWRITE_GLYPH_OFFSET[] glyphOffsets);
    }

    private class SimpleSource : IDWriteTextAnalysisSource {
        private IntPtr _t; private uint _l; private IntPtr _loc;
        public SimpleSource(string s) { _t = Marshal.StringToHGlobalUni(s); _l = (uint)s.Length; _loc = Marshal.StringToHGlobalUni("en-US"); }
        public void Dispose() { Marshal.FreeHGlobal(_t); Marshal.FreeHGlobal(_loc); }
        public int GetTextAtPosition(uint pos, out IntPtr textString, out uint textLength) {
            if (pos >= _l) { textString = IntPtr.Zero; textLength = 0; return 0; }
            textString = IntPtr.Add(_t, (int)(pos * 2)); textLength = _l - pos; return 0;
        }
        public int GetTextBeforePosition(uint pos, out IntPtr textString, out uint textLength) {
            if (pos == 0 || pos > _l) { textString = IntPtr.Zero; textLength = 0; return 0; }
            textString = _t; textLength = pos; return 0;
        }
        public int GetParagraphReadingDirection() { return 0; }
        public int GetLocaleName(uint pos, out uint textLength, out IntPtr localeName) { textLength = _l - pos; localeName = _loc; return 0; }
        public int GetNumberSubstitution(uint pos, out uint textLength, out IntPtr numberSubstitution) { textLength = _l - pos; numberSubstitution = IntPtr.Zero; return 0; }
    }

    private class SimpleSink : IDWriteTextAnalysisSink {
        public DWRITE_SCRIPT_ANALYSIS First;
        public bool HasFirst;
        public int SetScriptAnalysis(uint p, uint l, ref DWRITE_SCRIPT_ANALYSIS sa) { if (!HasFirst) { First = sa; HasFirst = true; } return 0; }
        public int SetLineBreakpoints(uint p, uint l, IntPtr bp) { return 0; }
        public int SetBidiLevel(uint p, uint l, byte e, byte r) { return 0; }
        public int SetNumberSubstitution(uint p, uint l, IntPtr ns) { return 0; }
    }

    [ComImport, Guid("a71efdb4-9fdb-4838-ad90-cfc3be8c3daf"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IDWriteFontFace1 {
        // IDWriteFontFace (15 methods: vtable slots 3..17)
        void _f0(); void _f1(); void _f2(); void _f3(); void _f4();
        void _f5(); void _f6(); void _f7(); void _f8(); void _f9();
        void _f10(); void _f11(); void _f12(); void _f13(); void _f14();
        // IDWriteFontFace1 (7 methods before GetKerningPairAdjustments)
        void _g0(); void _g1(); void _g2(); void _g3(); void _g4(); void _g5(); void _g6();
        [PreserveSig] int GetKerningPairAdjustments(uint glyphCount, [In, MarshalAs(UnmanagedType.LPArray)] ushort[] glyphIndices, [Out, MarshalAs(UnmanagedType.LPArray)] int[] glyphAdvanceAdjustments);
        [PreserveSig] [return: MarshalAs(UnmanagedType.Bool)] bool HasKerningPairs();
    }

    [DllImport("dwrite.dll")]
    private static extern int DWriteCreateFactory(int factoryType, ref Guid iid, out IDWriteFactory factory);

    public static void Run(string fontPath, string batchPath, float emSize, bool legacyKern, bool rtl) {
        string localFont = Path.Combine(Path.GetTempPath(), "im_dw_gpos_" + Guid.NewGuid().ToString("N") + ".ttf");
        File.Copy(fontPath, localFont, true);
        IntPtr fontFile = IntPtr.Zero, fontFace = IntPtr.Zero;
        try {
            Guid iid = new Guid("b859ee5a-d838-4b5b-a2e8-1adc7d93db48");
            IDWriteFactory factory;
            Marshal.ThrowExceptionForHR(DWriteCreateFactory(0, ref iid, out factory));
            Marshal.ThrowExceptionForHR(factory.CreateFontFileReference(localFont, IntPtr.Zero, out fontFile));
            Marshal.ThrowExceptionForHR(factory.CreateFontFace(1, 1, new IntPtr[] { fontFile }, 0, 0, out fontFace));
            IDWriteTextAnalyzer analyzer;
            Marshal.ThrowExceptionForHR(factory.CreateTextAnalyzer(out analyzer));

            var lines = File.ReadAllLines(batchPath, Encoding.UTF8);
            var sb = new StringBuilder();
            foreach (var raw in lines) {
                if (raw.Length == 0) continue;
                var src = new SimpleSource(raw);
                var sink = new SimpleSink();
                Marshal.ThrowExceptionForHR(analyzer.AnalyzeScript(src, 0, (uint)raw.Length, sink));
                src.Dispose();
                var sa = sink.First;
                uint maxG = (uint)(raw.Length * 3 + 16);
                var cmap = new ushort[raw.Length];
                var tprops = new ushort[raw.Length];
                var gids = new ushort[maxG];
                var gprops = new ushort[maxG];
                uint actual = 0;
                Marshal.ThrowExceptionForHR(analyzer.GetGlyphs(
                    raw, (uint)raw.Length, fontFace, false, rtl, ref sa, "en-US", IntPtr.Zero,
                    IntPtr.Zero, IntPtr.Zero, 0, maxG, cmap, tprops, gids, gprops, out actual));
                var advs = new float[actual];
                var offs = new DWRITE_GLYPH_OFFSET[actual];
                var kf = new DWRITE_FONT_FEATURE { nameTag = 0x6E72656Bu, parameter = 1 }; // 'kern' little-endian
                IntPtr kfPtr = Marshal.AllocHGlobal(Marshal.SizeOf(typeof(DWRITE_FONT_FEATURE)));
                IntPtr tfPtr = Marshal.AllocHGlobal(Marshal.SizeOf(typeof(DWRITE_TYPOGRAPHIC_FEATURES)));
                try {
                    Marshal.StructureToPtr(kf, kfPtr, false);
                    var tf = new DWRITE_TYPOGRAPHIC_FEATURES { features = kfPtr, featureCount = 1 };
                    Marshal.StructureToPtr(tf, tfPtr, false);
                    Marshal.ThrowExceptionForHR(analyzer.GetGlyphPlacements(
                        raw, cmap, tprops, (uint)raw.Length, gids, gprops, actual, fontFace, emSize,
                        false, rtl, ref sa, "en-US", new IntPtr[] { tfPtr }, new uint[] { (uint)raw.Length }, 1, advs, offs));
                } finally {
                    Marshal.FreeHGlobal(tfPtr);
                    Marshal.FreeHGlobal(kfPtr);
                }
                int[] kAdj = null;
                if (legacyKern) {
                    var ff1 = (IDWriteFontFace1)Marshal.GetObjectForIUnknown(fontFace);
                    if (ff1.HasKerningPairs()) {
                        kAdj = new int[actual];
                        Marshal.ThrowExceptionForHR(ff1.GetKerningPairAdjustments(actual, gids, kAdj));
                    }
                }
                for (uint i = 0; i < actual; i++) {
                    if (i > 0) sb.Append(";");
                    int adv = (int)Math.Round(advs[i]) + (kAdj != null ? kAdj[i] : 0);
                    sb.Append(gids[i]).Append(",")
                      .Append(adv).Append(",")
                      .Append((int)Math.Round(offs[i].advanceOffset)).Append(",")
                      .Append((int)Math.Round(offs[i].ascenderOffset));
                }
                sb.AppendLine();
            }
            Console.Write(sb.ToString());
        } finally {
            if (fontFace != IntPtr.Zero) Marshal.Release(fontFace);
            if (fontFile != IntPtr.Zero) Marshal.Release(fontFile);
            if (File.Exists(localFont)) {
                try { File.Delete(localFont); } catch (IOException ex) { Console.Error.WriteLine("cleanup temp font: " + ex.Message); }
            }
        }
    }
}
"@
Add-Type -TypeDefinition $code -Language CSharp
[DwGposProbe]::Run($FontPath, $BatchPath, $EmSize, $LegacyKern.IsPresent, $RightToLeft.IsPresent)
