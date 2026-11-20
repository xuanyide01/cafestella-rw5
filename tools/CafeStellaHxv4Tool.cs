using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;

public sealed class HxSplitMix64
{
    private ulong _state;
    public HxSplitMix64(ulong seed) { _state = seed; }
    public ulong Next()
    {
        unchecked
        {
            _state += 0x9E3779B97F4A7C15UL;
            ulong z = _state;
            z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
            z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
            return z ^ (z >> 31);
        }
    }
}

public static class BitOps
{
    public static ulong RotL64(ulong x, int k)
    {
        return (x << k) | (x >> (64 - k));
    }
}

public interface IHxRng
{
    uint NextU32();
}

public sealed class Xoroshiro128PlusPlus : IHxRng
{
    private ulong _s0, _s1;
    public Xoroshiro128PlusPlus(ulong s0, ulong s1) { _s0 = s0; _s1 = s1; }
    public uint NextU32()
    {
        unchecked
        {
            ulong s0 = _s0, s1 = _s1;
            ulong res = BitOps.RotL64(s0 + s1, 17) + s0;
            s1 ^= s0;
            _s0 = BitOps.RotL64(s0, 49) ^ s1 ^ (s1 << 21);
            _s1 = BitOps.RotL64(s1, 28);
            return (uint)res;
        }
    }
}

public sealed class Xoroshiro128StarStar : IHxRng
{
    private ulong _s0, _s1;
    public Xoroshiro128StarStar(ulong s0, ulong s1) { _s0 = s0; _s1 = s1; }
    public uint NextU32()
    {
        unchecked
        {
            ulong s0 = _s0, s1 = _s1;
            ulong res = BitOps.RotL64(s0 * 5UL, 7) * 9UL;
            s1 ^= s0;
            _s0 = BitOps.RotL64(s0, 24) ^ s1 ^ (s1 << 16);
            _s1 = BitOps.RotL64(s1, 37);
            return (uint)res;
        }
    }
}

public enum OpCode : byte
{
    MovEdiArg, PushEbx, PopEbx, PushEcx, PopEcx,
    MovEbxEax, MovEaxEdi, MovEcxEbx, MovEaxEbx,
    AndEcx0F, ShrEbx1, ShlEax1, ShrEaxCl, ShlEaxCl,
    OrEaxEbx, NotEax, NegEax, DecEax, IncEax,
    AddEaxEbx, SubEaxEbx, ImulEaxEbx,
    AddEaxImmed, SubEaxImmed, AndEbxImmed, AndEaxImmed, XorEaxImmed, MovEaxImmed,
    MovEaxIndirect, Retn
}

public struct Insn
{
    public OpCode Op;
    public uint Imm;
}

public sealed class HxVmProgram
{
    private const int MaxLen = 0x80;
    private readonly uint[] _ctrlInv;
    private readonly IHxRng _rng;
    private readonly List<Insn> _code = new List<Insn>(64);
    private int _length;

    public HxVmProgram(uint seed, uint[] ctrlInv, int randomType)
    {
        _ctrlInv = ctrlInv;
        ulong initSeed = ((ulong)seed) | (((ulong)(~seed)) << 32);
        var sm = new HxSplitMix64(initSeed);
        ulong s0 = sm.Next();
        ulong s1 = sm.Next();
        _rng = (randomType == 0) ? (IHxRng)new Xoroshiro128PlusPlus(s0, s1) : new Xoroshiro128StarStar(s0, s1);
    }

    public void Clear() { _code.Clear(); _length = 0; }
    public uint GetRandom() { return _rng.NextU32(); }
    public bool EmitNop(int count)
    {
        if (_length + count > MaxLen) return false;
        _length += count;
        return true;
    }
    public bool Emit(OpCode op, int byteLen)
    {
        if (_length + byteLen > MaxLen) return false;
        _code.Add(new Insn { Op = op, Imm = 0 });
        _length += byteLen;
        return true;
    }
    public bool EmitImmForPrev(uint val)
    {
        if (_length + 4 > MaxLen) return false;
        var prev = _code[_code.Count - 1];
        prev.Imm = val;
        _code[_code.Count - 1] = prev;
        _length += 4;
        return true;
    }

    public uint Execute(uint arg)
    {
        unchecked
        {
            uint eax = 0, ebx = 0, ecx = 0, edi = 0;
            uint[] stack = new uint[16];
            int sp = 0;
            int n = _code.Count;
            for (int i = 0; i < n; i++)
            {
                Insn ins = _code[i];
                switch (ins.Op)
                {
                    case OpCode.MovEdiArg: edi = arg; break;
                    case OpCode.PushEbx: stack[sp++] = ebx; break;
                    case OpCode.PopEbx: ebx = stack[--sp]; break;
                    case OpCode.PushEcx: stack[sp++] = ecx; break;
                    case OpCode.PopEcx: ecx = stack[--sp]; break;
                    case OpCode.MovEbxEax: ebx = eax; break;
                    case OpCode.MovEaxEdi: eax = edi; break;
                    case OpCode.MovEcxEbx: ecx = ebx; break;
                    case OpCode.MovEaxEbx: eax = ebx; break;
                    case OpCode.AndEcx0F: ecx &= 0x0FU; break;
                    case OpCode.ShrEbx1: ebx >>= 1; break;
                    case OpCode.ShlEax1: eax <<= 1; break;
                    case OpCode.ShrEaxCl: eax >>= (int)(ecx & 31U); break;
                    case OpCode.ShlEaxCl: eax <<= (int)(ecx & 31U); break;
                    case OpCode.OrEaxEbx: eax |= ebx; break;
                    case OpCode.NotEax: eax = ~eax; break;
                    case OpCode.NegEax: eax = (uint)(-(int)eax); break;
                    case OpCode.DecEax: eax -= 1U; break;
                    case OpCode.IncEax: eax += 1U; break;
                    case OpCode.AddEaxEbx: eax += ebx; break;
                    case OpCode.SubEaxEbx: eax -= ebx; break;
                    case OpCode.ImulEaxEbx: eax *= ebx; break;
                    case OpCode.AddEaxImmed: eax += ins.Imm; break;
                    case OpCode.SubEaxImmed: eax -= ins.Imm; break;
                    case OpCode.AndEbxImmed: ebx &= ins.Imm; break;
                    case OpCode.AndEaxImmed: eax &= ins.Imm; break;
                    case OpCode.XorEaxImmed: eax ^= ins.Imm; break;
                    case OpCode.MovEaxImmed: eax = ins.Imm; break;
                    case OpCode.MovEaxIndirect: eax = ~_ctrlInv[eax]; break;
                    case OpCode.Retn:
                        if (sp != 0) throw new InvalidOperationException("Stack not empty");
                        return eax;
                }
            }
            throw new InvalidOperationException("Missing Retn");
        }
    }
}

public sealed class HxCipherEngine
{
    public readonly uint Mask;
    public readonly uint Offset;
    public readonly ulong FilterKey;
    private readonly byte[] _prolog;
    private readonly byte[] _odd;
    private readonly byte[] _even;
    private readonly uint[] _ctrlInv;
    private readonly int _randomType;
    private readonly HxVmProgram[] _programs = new HxVmProgram[0x80];

    public HxCipherEngine(uint mask, uint offset, ulong filterKey, int randomType, byte[] prolog, byte[] odd, byte[] even, uint[] ctrlInv)
    {
        Mask = mask;
        Offset = offset;
        FilterKey = filterKey;
        _randomType = randomType;
        _prolog = prolog;
        _odd = odd;
        _even = even;
        _ctrlInv = ctrlInv;
        for (uint s = 0; s < 0x80; s++)
            _programs[s] = GenerateProgram(s);
    }

    private HxVmProgram GenerateProgram(uint seed)
    {
        var p = new HxVmProgram(seed, _ctrlInv, _randomType);
        for (int stage = 5; stage >= 1; stage--)
        {
            if (p.EmitNop(5) && p.Emit(OpCode.MovEdiArg, 4) && EmitBody(p, stage) && p.EmitNop(5) && p.Emit(OpCode.Retn, 1))
                return p;
            p.Clear();
        }
        throw new InvalidOperationException("Failed to emit HxVmProgram");
    }

    private bool EmitBody(HxVmProgram p, int stage)
    {
        if (stage == 1) return EmitProlog(p);
        if (!p.Emit(OpCode.PushEbx, 1)) return false;
        bool ok1 = ((p.GetRandom() & 1U) != 0) ? EmitBody(p, stage - 1) : EmitBody2(p, stage - 1);
        if (!ok1 || !p.Emit(OpCode.MovEbxEax, 2)) return false;
        bool ok2 = ((p.GetRandom() & 1U) != 0) ? EmitBody(p, stage - 1) : EmitBody2(p, stage - 1);
        return ok2 && EmitOdd(p) && p.Emit(OpCode.PopEbx, 1);
    }

    private bool EmitBody2(HxVmProgram p, int stage)
    {
        if (stage == 1) return EmitProlog(p);
        bool ok = ((p.GetRandom() & 1U) != 0) ? EmitBody(p, stage - 1) : EmitBody2(p, stage - 1);
        return ok && EmitEven(p);
    }

    private bool EmitProlog(HxVmProgram p)
    {
        switch (_prolog[p.GetRandom() % 3U])
        {
            case 2:
                if (!p.EmitNop(5) || !p.Emit(OpCode.MovEaxImmed, 2)) return false;
                uint rnd = p.GetRandom() & 0x3FFU;
                return p.EmitImmForPrev(rnd) && p.Emit(OpCode.MovEaxIndirect, 0);
            case 1:
                return p.Emit(OpCode.MovEaxEdi, 2);
            case 0:
                if (!p.Emit(OpCode.MovEaxImmed, 1)) return false;
                return p.EmitImmForPrev(p.GetRandom());
            default:
                return true;
        }
    }

    private bool EmitEven(HxVmProgram p)
    {
        switch (_even[p.GetRandom() & 7U])
        {
            case 0: return p.Emit(OpCode.NotEax, 2);
            case 1: return p.Emit(OpCode.DecEax, 1);
            case 2: return p.Emit(OpCode.NegEax, 2);
            case 3: return p.Emit(OpCode.IncEax, 1);
            case 4: return p.EmitNop(5) && p.Emit(OpCode.AndEaxImmed, 1) && p.EmitImmForPrev(0x3FFU) && p.Emit(OpCode.MovEaxIndirect, 3);
            case 5:
                return p.Emit(OpCode.PushEbx, 1) && p.Emit(OpCode.MovEbxEax, 2)
                    && p.Emit(OpCode.AndEbxImmed, 2) && p.EmitImmForPrev(0xAAAAAAAAU)
                    && p.Emit(OpCode.AndEaxImmed, 1) && p.EmitImmForPrev(0x55555555U)
                    && p.Emit(OpCode.ShrEbx1, 2) && p.Emit(OpCode.ShlEax1, 2)
                    && p.Emit(OpCode.OrEaxEbx, 2) && p.Emit(OpCode.PopEbx, 1);
            case 6:
                if (!p.Emit(OpCode.XorEaxImmed, 1)) return false;
                return p.EmitImmForPrev(p.GetRandom());
            case 7:
                OpCode op = ((p.GetRandom() & 1U) != 0) ? OpCode.AddEaxImmed : OpCode.SubEaxImmed;
                if (!p.Emit(op, 1)) return false;
                return p.EmitImmForPrev(p.GetRandom());
            default:
                return true;
        }
    }

    private bool EmitOdd(HxVmProgram p)
    {
        switch (_odd[p.GetRandom() % 6U])
        {
            case 0:
                return p.Emit(OpCode.PushEcx, 1) && p.Emit(OpCode.MovEcxEbx, 2)
                    && p.Emit(OpCode.AndEcx0F, 3) && p.Emit(OpCode.ShrEaxCl, 2) && p.Emit(OpCode.PopEcx, 1);
            case 1:
                return p.Emit(OpCode.PushEcx, 1) && p.Emit(OpCode.MovEcxEbx, 2)
                    && p.Emit(OpCode.AndEcx0F, 3) && p.Emit(OpCode.ShlEaxCl, 2) && p.Emit(OpCode.PopEcx, 1);
            case 2: return p.Emit(OpCode.AddEaxEbx, 2);
            case 3: return p.Emit(OpCode.NegEax, 2) && p.Emit(OpCode.AddEaxEbx, 2);
            case 4: return p.Emit(OpCode.ImulEaxEbx, 3);
            case 5: return p.Emit(OpCode.SubEaxEbx, 2);
            default: return true;
        }
    }

    public void ExecuteXCode(uint h, out uint r0, out uint r1)
    {
        uint seed = h & 0x7FU;
        h >>= 7;
        var prog = _programs[seed];
        r0 = prog.Execute(h);
        r1 = prog.Execute(~h);
    }

    public HxEntryDecryptor CreateDecryptor(ulong entryId, ulong entryKey)
    {
        ulong ek = entryKey;
        if ((entryId & 0x100000000UL) == 0)
            ek ^= FilterKey;
        ulong hdrSeed = ~ek;

        uint r0, r1;
        ExecuteXCode((uint)(ek & 0xFFFFFFFFUL), out r0, out r1);
        ulong fk0 = ((ulong)r0) | (((ulong)r1) << 32);

        ExecuteXCode((uint)((ek >> 32) & 0xFFFFFFFFUL), out r0, out r1);
        ulong fk1 = ((ulong)r0) | (((ulong)r1) << 32);

        long splitPos = (long)(((ulong)Offset + ((ek >> 16) & (ulong)Mask)) & 0xFFFFFFFFUL);

        byte[] headerKey = new byte[16];
        ExecuteXCode((uint)(hdrSeed & 0xFFFFFFFFUL), out r0, out r1);
        ulong v5 = ~(((ulong)r0) | (((ulong)r1) << 32));
        for (int i = 0, shift = 56; i < 8; i++, shift -= 8)
            headerKey[i] = (byte)((v5 >> shift) & 0xFFUL);

        ExecuteXCode((uint)(v5 & 0xFFFFFFFFUL), out r0, out r1);
        v5 = ~(((ulong)r0) | (((ulong)r1) << 32));
        for (int i = 0, shift = 56; i < 8; i++, shift -= 8)
            headerKey[8 + i] = (byte)((v5 >> shift) & 0xFFUL);

        return new HxEntryDecryptor(fk0, fk1, splitPos, headerKey);
    }
}

public sealed class HxEntryDecryptor
{
    private readonly byte _fdk0, _k0a, _k0b;
    private readonly long _p0a, _p0b;
    private readonly byte _fdk1, _k1a, _k1b;
    private readonly long _p1a, _p1b;
    private readonly long _splitPos;
    private readonly byte[] _headerKey;

    public HxEntryDecryptor(ulong fk0, ulong fk1, long splitPos, byte[] headerKey)
    {
        _splitPos = splitPos;
        _headerKey = headerKey;
        InitSpan(fk0, out _fdk0, out _k0a, out _k0b, out _p0a, out _p0b);
        InitSpan(fk1, out _fdk1, out _k1a, out _k1b, out _p1a, out _p1b);
    }

    private static void InitSpan(ulong fk, out byte fdk, out byte ka, out byte kb, out long pa, out long pb)
    {
        uint dk = (uint)((fk >> 8) & 0xFFFFUL);
        byte f = (byte)(fk & 0xFFUL);
        if (f == 0) f = 0xA5;
        fdk = f;
        ka = (byte)(dk & 0xFFU);
        kb = (byte)((dk >> 8) & 0xFFU);
        pa = (long)((fk >> 48) & 0xFFFFUL);
        pb = (long)((fk >> 32) & 0xFFFFUL);
        if (pa == pb) pb += 1;
    }

    public void DecryptInPlace(long virtualPos, byte[] buf, int offset, int count)
    {
        if (count <= 0) return;
        if (virtualPos < 16)
        {
            long endH = Math.Min(virtualPos + count, 16L);
            for (long p = virtualPos; p < endH; p++)
                buf[offset + (int)(p - virtualPos)] ^= _headerKey[(int)p];
        }
        long endPos = virtualPos + count;
        if (endPos <= _splitPos)
        {
            DecryptSpan(virtualPos, buf, offset, count, _fdk0, _k0a, _k0b, _p0a, _p0b);
        }
        else if (virtualPos >= _splitPos)
        {
            DecryptSpan(virtualPos, buf, offset, count, _fdk1, _k1a, _k1b, _p1a, _p1b);
        }
        else
        {
            int len0 = (int)(_splitPos - virtualPos);
            DecryptSpan(virtualPos, buf, offset, len0, _fdk0, _k0a, _k0b, _p0a, _p0b);
            DecryptSpan(_splitPos, buf, offset + len0, count - len0, _fdk1, _k1a, _k1b, _p1a, _p1b);
        }
    }

    private static void DecryptSpan(long startPos, byte[] buf, int offset, int count, byte fdk, byte ka, byte kb, long pa, long pb)
    {
        if (fdk != 0)
        {
            int end = offset + count;
            for (int i = offset; i < end; i++)
                buf[i] ^= fdk;
        }
        if (ka != 0 && pa >= startPos && pa < startPos + count)
            buf[offset + (int)(pa - startPos)] ^= ka;
        if (kb != 0 && pb >= startPos && pb < startPos + count)
            buf[offset + (int)(pb - startPos)] ^= kb;
    }
}

public static class CafeStellaHxv4Tool
{
    private static uint ComputeAdler32(byte[] data, int len)
    {
        const uint MOD = 65521U;
        uint a = 1U, b = 0U;
        int i = 0;
        while (i < len)
        {
            int chunk = Math.Min(5552, len - i);
            for (int j = 0; j < chunk; j++)
            {
                a += data[i++];
                b += a;
            }
            a %= MOD;
            b %= MOD;
        }
        return (b << 16) | a;
    }

    private static void ReadExact(Stream s, byte[] buf, int offset, int count)
    {
        int readTotal = 0;
        while (readTotal < count)
        {
            int r = s.Read(buf, offset + readTotal, count - readTotal);
            if (r <= 0) throw new EndOfStreamException("Unexpected EOF");
            readTotal += r;
        }
    }

    private static byte[] DecompressPrefix(byte[] packed, int maxOutBytes, bool full)
    {
        if (packed.Length < 2) return new byte[0];
        using (var ms = new MemoryStream(packed, 2, packed.Length - (full ? 6 : 2)))
        using (var ds = new DeflateStream(ms, CompressionMode.Decompress))
        {
            if (full)
            {
                using (var outMs = new MemoryStream())
                {
                    ds.CopyTo(outMs);
                    return outMs.ToArray();
                }
            }
            else
            {
                byte[] tmp = new byte[maxOutBytes];
                int got = 0;
                while (got < maxOutBytes)
                {
                    int r = ds.Read(tmp, got, maxOutBytes - got);
                    if (r <= 0) break;
                    got += r;
                }
                if (got == tmp.Length) return tmp;
                byte[] res = new byte[got];
                Buffer.BlockCopy(tmp, 0, res, 0, got);
                return res;
            }
        }
    }

    private static byte[] ReadEntryFull(FileStream fs, ArrayList segments, long expectedOrig, HxEntryDecryptor dec)
    {
        byte[] output = new byte[expectedOrig];
        int outPos = 0;
        foreach (ArrayList seg in segments)
        {
            int segFlags = Convert.ToInt32(seg[0]);
            long segOffset = Convert.ToInt64(seg[1]);
            int origSize = Convert.ToInt32(seg[2]);
            int packedSize = Convert.ToInt32(seg[3]);
            byte[] packed = new byte[packedSize];
            fs.Position = segOffset;
            ReadExact(fs, packed, 0, packedSize);
            byte[] plainSeg;
            if ((segFlags & 7) == 1)
                plainSeg = DecompressPrefix(packed, origSize, true);
            else
                plainSeg = packed;
            if (plainSeg.Length != origSize)
                throw new InvalidDataException("Segment decompressed size mismatch");
            if (dec != null)
                dec.DecryptInPlace(outPos, plainSeg, 0, origSize);
            Buffer.BlockCopy(plainSeg, 0, output, outPos, origSize);
            outPos += origSize;
        }
        return output;
    }

    private static byte[] ReadEntryPrefix(FileStream fs, ArrayList segments, int maxPlainBytes, HxEntryDecryptor dec)
    {
        if (segments.Count == 0) return new byte[0];
        ArrayList seg0 = (ArrayList)segments[0];
        int segFlags = Convert.ToInt32(seg0[0]);
        long segOffset = Convert.ToInt64(seg0[1]);
        int origSize = Convert.ToInt32(seg0[2]);
        int packedSize = Convert.ToInt32(seg0[3]);
        int wantPlain = Math.Min(origSize, maxPlainBytes);
        byte[] plainSeg;
        fs.Position = segOffset;
        if ((segFlags & 7) == 1)
        {
            int readPacked = Math.Min(packedSize, Math.Max(65536, maxPlainBytes * 2));
            byte[] packed = new byte[readPacked];
            ReadExact(fs, packed, 0, readPacked);
            plainSeg = DecompressPrefix(packed, wantPlain, false);
        }
        else
        {
            plainSeg = new byte[wantPlain];
            ReadExact(fs, plainSeg, 0, wantPlain);
        }
        if (dec != null)
            dec.DecryptInPlace(0, plainSeg, 0, plainSeg.Length);
        return plainSeg;
    }

    private static uint ReadU32BE(byte[] b, int o)
    {
        return ((uint)b[o] << 24) | ((uint)b[o + 1] << 16) | ((uint)b[o + 2] << 8) | b[o + 3];
    }

    private static Dictionary<string, object> ClassifyHeader(byte[] head, long totalLen)
    {
        var info = new Dictionary<string, object>();
        string kind = "BINARY";
        string extGuess = ".bin";
        int width = 0, height = 0, bpp = 0, colorType = -1;
        bool hasAlpha = false, hasTrns = false;

        int n = head.Length;
        if (n >= 8 && head[0] == 0x89 && head[1] == 0x50 && head[2] == 0x4E && head[3] == 0x47 &&
            head[4] == 0x0D && head[5] == 0x0A && head[6] == 0x1A && head[7] == 0x0A)
        {
            kind = "PNG";
            extGuess = ".png";
            if (n >= 29 && head[12] == (byte)'I' && head[13] == (byte)'H' && head[14] == (byte)'D' && head[15] == (byte)'R')
            {
                width = (int)ReadU32BE(head, 16);
                height = (int)ReadU32BE(head, 20);
                int bitDepth = head[24];
                colorType = head[25];
                int channels = (colorType == 2) ? 3 : (colorType == 6) ? 4 : (colorType == 4) ? 2 : 1;
                bpp = bitDepth * channels;
                hasAlpha = (colorType == 4 || colorType == 6);
                int pos = 8;
                while (pos + 8 <= n)
                {
                    int clen = (int)ReadU32BE(head, pos);
                    string ctype = Encoding.ASCII.GetString(head, pos + 4, 4);
                    if (ctype == "tRNS") { hasTrns = true; hasAlpha = true; break; }
                    if (ctype == "IDAT" || ctype == "IEND") break;
                    if (clen < 0 || pos + 12 + clen > n) break;
                    pos += 12 + clen;
                }
            }
        }
        else if (n >= 11 && Encoding.ASCII.GetString(head, 0, 6) == "TLG0.0")
        {
            kind = "TLG0";
            extGuess = ".tlg";
            if (n >= 32)
            {
                string sub = Encoding.ASCII.GetString(head, 15, 6);
                info["tlgSub"] = sub;
                if (sub == "TLG5.0" && n >= 38)
                {
                    int colors = head[26];
                    width = BitConverter.ToInt32(head, 27);
                    height = BitConverter.ToInt32(head, 31);
                    bpp = colors * 8;
                    colorType = colors;
                    hasAlpha = (colors == 4);
                }
                else if (sub == "TLG6.0" && n >= 41)
                {
                    int colors = head[26];
                    width = BitConverter.ToInt32(head, 30);
                    height = BitConverter.ToInt32(head, 34);
                    bpp = colors * 8;
                    colorType = colors;
                    hasAlpha = (colors == 4);
                }
            }
        }
        else if (n >= 15 && Encoding.ASCII.GetString(head, 0, 6) == "TLG5.0")
        {
            kind = "TLG5";
            extGuess = ".tlg";
            if (n >= 23)
            {
                int colors = head[11];
                width = BitConverter.ToInt32(head, 12);
                height = BitConverter.ToInt32(head, 16);
                bpp = colors * 8;
                colorType = colors;
                hasAlpha = (colors == 4);
            }
        }
        else if (n >= 15 && Encoding.ASCII.GetString(head, 0, 6) == "TLG6.0")
        {
            kind = "TLG6";
            extGuess = ".tlg";
            if (n >= 26)
            {
                int colors = head[11];
                width = BitConverter.ToInt32(head, 15);
                height = BitConverter.ToInt32(head, 19);
                bpp = colors * 8;
                colorType = colors;
                hasAlpha = (colors == 4);
            }
        }
        else if (n >= 4 && head[0] == (byte)'P' && head[1] == (byte)'S' && head[2] == (byte)'B' && head[3] == 0)
        {
            kind = "PSB";
            extGuess = ".psb";
            if (n >= 8) info["psbVersion"] = BitConverter.ToUInt16(head, 4);
        }
        else if (n >= 8 && head[0] == (byte)'M' && head[1] == (byte)'D' && head[2] == (byte)'F' && head[3] == 0)
        {
            kind = "MDF";
            extGuess = ".psb";
            info["mdfUnpackedSize"] = BitConverter.ToUInt32(head, 4);
        }
        else if (n >= 8 && Encoding.ASCII.GetString(head, 0, 8) == "TJS/4s0\0")
        {
            kind = "TJS4s0";
            extGuess = ".pbd";
        }
        else if (n >= 8 && Encoding.ASCII.GetString(head, 0, 8) == "TJS/ns0\0")
        {
            kind = "TJSns0";
            extGuess = ".pbd";
        }
        else if (n >= 8 && Encoding.ASCII.GetString(head, 0, 8) == "TJS2100\0")
        {
            kind = "TJS2100";
            extGuess = ".tjs";
        }
        else if (n >= 5 && head[0] == 0xFE && head[1] == 0xFE && head[3] == 0xFF && head[4] == 0xFE)
        {
            kind = "SimpleCrypt";
            extGuess = ".txt";
            info["cryptMode"] = (int)head[2];
        }
        else if (n >= 2 && head[0] == 0xFF && head[1] == 0xFE)
        {
            kind = "UTF16LE";
            extGuess = ".txt";
        }
        else if (n >= 3 && head[0] == 0xEF && head[1] == 0xBB && head[2] == 0xBF)
        {
            kind = "UTF8_BOM";
            extGuess = ".txt";
        }
        else if (n >= 3 && head[0] == 0xFF && head[1] == 0xD8 && head[2] == 0xFF)
        {
            kind = "JPEG";
            extGuess = ".jpg";
            int pos = 2;
            while (pos + 9 < n)
            {
                if (head[pos] != 0xFF) { pos++; continue; }
                byte marker = head[pos + 1];
                if (marker == 0xFF) { pos++; continue; }
                if (marker == 0xD8 || marker == 0xD9) { pos += 2; continue; }
                int segLen = (head[pos + 2] << 8) | head[pos + 3];
                if (marker == 0xC0 || marker == 0xC1 || marker == 0xC2)
                {
                    int prec = head[pos + 4];
                    height = (head[pos + 5] << 8) | head[pos + 6];
                    width = (head[pos + 7] << 8) | head[pos + 8];
                    int comps = head[pos + 9];
                    bpp = prec * comps;
                    colorType = comps;
                    hasAlpha = false;
                    break;
                }
                if (segLen < 2) break;
                pos += 2 + segLen;
            }
        }
        else if (n >= 12 && Encoding.ASCII.GetString(head, 0, 4) == "RIFF" && Encoding.ASCII.GetString(head, 8, 4) == "WEBP")
        {
            kind = "WEBP";
            extGuess = ".webp";
            if (n >= 30)
            {
                string vp = Encoding.ASCII.GetString(head, 12, 4);
                if (vp == "VP8X")
                {
                    hasAlpha = (head[20] & 0x10) != 0;
                    width = 1 + (head[24] | (head[25] << 8) | (head[26] << 16));
                    height = 1 + (head[27] | (head[28] << 8) | (head[29] << 16));
                    bpp = hasAlpha ? 32 : 24;
                }
                else if (vp == "VP8L" && n >= 25)
                {
                    uint b0 = BitConverter.ToUInt32(head, 21);
                    width = (int)(b0 & 0x3FFFU) + 1;
                    height = (int)((b0 >> 14) & 0x3FFFU) + 1;
                    hasAlpha = ((b0 >> 28) & 1U) != 0;
                    bpp = hasAlpha ? 32 : 24;
                }
                else if (vp == "VP8 " && n >= 30)
                {
                    width = BitConverter.ToUInt16(head, 26) & 0x3FFF;
                    height = BitConverter.ToUInt16(head, 28) & 0x3FFF;
                    hasAlpha = false;
                    bpp = 24;
                }
            }
        }
        else if (n >= 12 && Encoding.ASCII.GetString(head, 0, 4) == "RIFF" && Encoding.ASCII.GetString(head, 8, 4) == "WAVE")
        {
            kind = "WAV";
            extGuess = ".wav";
        }
        else if (n >= 4 && Encoding.ASCII.GetString(head, 0, 4) == "OggS")
        {
            string sub = Encoding.ASCII.GetString(head, 0, Math.Min(n, 64));
            if (sub.Contains("OpusHead")) { kind = "OGG_OPUS"; extGuess = ".opus"; }
            else if (sub.Contains("theora")) { kind = "OGG_THEORA"; extGuess = ".ogv"; }
            else { kind = "OGG_VORBIS"; extGuess = ".ogg"; }
        }
        else if (n >= 4 && Encoding.ASCII.GetString(head, 0, 4) == "OTTO")
        {
            kind = "OTF";
            extGuess = ".otf";
        }
        else if (n >= 4 && ((head[0] == 0 && head[1] == 1 && head[2] == 0 && head[3] == 0) || Encoding.ASCII.GetString(head, 0, 4) == "ttcf"))
        {
            kind = "TTF";
            extGuess = ".ttf";
        }
        else if (n >= 16 && head[0] == 0x30 && head[1] == 0x26 && head[2] == 0xB2 && head[3] == 0x75)
        {
            kind = "WMV_ASF";
            extGuess = ".wmv";
        }
        else if (n >= 12 && Encoding.ASCII.GetString(head, 4, 4) == "ftyp")
        {
            kind = "MP4";
            extGuess = ".mp4";
        }
        else if (n >= 4 && head[0] == 0x00 && head[1] == 0x00 && head[2] == 0x01 && (head[3] == 0xBA || head[3] == 0xB3))
        {
            kind = "MPEG";
            extGuess = ".mpg";
        }
        else if (n >= 4 && Encoding.ASCII.GetString(head, 0, 4) == "AJPM")
        {
            kind = "AJPM";
            extGuess = ".ajp";
        }
        else if (n >= 4 && Encoding.ASCII.GetString(head, 0, 4) == "TFT\0")
        {
            kind = "TFT_FONT";
            extGuess = ".tft";
        }
        else if (n >= 2 && head[0] == (byte)'B' && head[1] == (byte)'M')
        {
            kind = "BMP";
            extGuess = ".bmp";
            if (n >= 30)
            {
                width = BitConverter.ToInt32(head, 18);
                height = Math.Abs(BitConverter.ToInt32(head, 22));
                bpp = BitConverter.ToUInt16(head, 28);
                hasAlpha = (bpp == 32);
            }
        }
        else if (n >= 4 && Encoding.ASCII.GetString(head, 0, 4) == "8BPS")
        {
            kind = "PSD";
            extGuess = ".psd";
        }
        else if (n >= 4 && Encoding.ASCII.GetString(head, 0, 4) == "DDS ")
        {
            kind = "DDS";
            extGuess = ".dds";
        }
        else if (n > 0)
        {
            int checkLen = Math.Min(n, 512);
            int bad = 0;
            for (int i = 0; i < checkLen; i++)
            {
                byte c = head[i];
                if (c == 0) { bad = 999; break; }
                if (c < 9 || (c > 13 && c < 32)) bad++;
            }
            if (bad == 0)
            {
                kind = "TEXT";
                extGuess = ".txt";
            }
        }

        info["kind"] = kind;
        info["extGuess"] = extGuess;
        if (width > 0 || height > 0)
        {
            info["width"] = width;
            info["height"] = height;
            info["bpp"] = bpp;
            info["colorType"] = colorType;
            info["hasAlpha"] = hasAlpha;
            if (hasTrns) info["hasTrns"] = true;
        }
        int hexLen = Math.Min(n, 16);
        var sb = new StringBuilder(hexLen * 2);
        for (int i = 0; i < hexLen; i++) sb.Append(head[i].ToString("x2"));
        info["headHex"] = sb.ToString();
        return info;
    }

    private static bool ShouldExtractFull(string arcName, string kind, long origSize, int psbSeenInArc, int binSeenInArc)
    {
        if (kind == "TJS4s0" || kind == "TJSns0" || kind == "TJS2100" || kind == "SimpleCrypt" || kind == "UTF16LE" || kind == "UTF8_BOM" || kind == "TEXT")
        {
            return origSize <= 16 * 1024 * 1024;
        }
        if (kind == "OTF" || kind == "TTF")
        {
            return arcName == "data.xp3" || arcName == "patch.xp3";
        }
        if (kind == "BINARY")
        {
            if (arcName == "data.xp3" || arcName == "patch.xp3" || arcName == "main.xp3" || arcName == "uipsd.xp3")
                return origSize <= 16 * 1024 * 1024;
            return origSize <= 65536 || binSeenInArc < 15;
        }
        if (kind == "PSB" || kind == "MDF")
        {
            if (arcName == "data.xp3" || arcName == "patch.xp3" || arcName == "scn.xp3" || arcName == "main.xp3")
                return origSize <= 16 * 1024 * 1024;
            if (origSize <= 2 * 1024 * 1024 || psbSeenInArc < 5)
                return true;
        }
        return false;
    }

    private static HxCipherEngine LoadEngine(JavaScriptSerializer json, string reportsDir)
    {
        var scheme = json.Deserialize<Dictionary<string, object>>(File.ReadAllText(Path.Combine(reportsDir, "cafestella_hxv4_scheme.json"), Encoding.UTF8));
        uint mask = Convert.ToUInt32(scheme["mask"]);
        uint offset = Convert.ToUInt32(scheme["offset"]);
        ulong filterKey = ulong.Parse((string)scheme["filterKey"], CultureInfo.InvariantCulture);
        int randomType = Convert.ToInt32(scheme["randomType"]);
        byte[] prolog = ((ArrayList)scheme["prologOrder"]).Cast<object>().Select(Convert.ToByte).ToArray();
        byte[] odd = ((ArrayList)scheme["oddBranchOrder"]).Cast<object>().Select(Convert.ToByte).ToArray();
        byte[] even = ((ArrayList)scheme["evenBranchOrder"]).Cast<object>().Select(Convert.ToByte).ToArray();
        uint[] ctrlInv = ((ArrayList)scheme["controlBlockInvU32"]).Cast<object>().Select(Convert.ToUInt32).ToArray();
        return new HxCipherEngine(mask, offset, filterKey, randomType, prolog, odd, even, ctrlInv);
    }

    public static int Main(string[] args)
    {
        if (args.Length < 1)
        {
            Console.Error.WriteLine("Usage:");
            Console.Error.WriteLine("  CafeStellaHxv4Tool probe <gameDir> <reportsDir> <extractOutDir> <commaArchivesOrALL>");
            Console.Error.WriteLine("  CafeStellaHxv4Tool extract <gameDir> <reportsDir> <archiveName> <outDir> <commaIndicesOrALL>");
            return 1;
        }
        string mode = args[0].ToLowerInvariant();
        if (mode == "extract")
        {
            if (args.Length < 6)
            {
                Console.Error.WriteLine("Usage: CafeStellaHxv4Tool extract <gameDir> <reportsDir> <archiveName> <outDir> <commaIndicesOrALL>");
                return 1;
            }
            return RunExtract(args[1], args[2], args[3], args[4], args[5]);
        }
        else if (mode == "probe")
        {
            if (args.Length < 5)
            {
                Console.Error.WriteLine("Usage: CafeStellaHxv4Tool probe <gameDir> <reportsDir> <extractOutDir> <commaArchivesOrALL>");
                return 1;
            }
            return RunProbe(args[1], args[2], args[3], args[4]);
        }
        else
        {
            Console.Error.WriteLine("Unknown mode: " + mode);
            return 1;
        }
    }

    private static int RunExtract(string gameDir, string reportsDir, string arcName, string outDir, string indicesArg)
    {
        var json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue, RecursionLimit = 256 };
        var engine = LoadEngine(json, reportsDir);
        var hxv4Tables = json.Deserialize<Dictionary<string, object>>(File.ReadAllText(Path.Combine(reportsDir, "hxv4_decrypted_tables.json"), Encoding.UTF8));
        var rawEntries = json.Deserialize<ArrayList>(File.ReadAllText(Path.Combine(reportsDir, arcName + ".raw_entries.json"), Encoding.UTF8));
        var hxList = (ArrayList)hxv4Tables[arcName];
        var hxByUname = new Dictionary<string, Dictionary<string, object>>(hxList.Count);
        foreach (Dictionary<string, object> item in hxList)
            hxByUname[(string)item["unicode_name"]] = item;

        HashSet<int> targetIndices = null;
        if (indicesArg != "ALL")
        {
            targetIndices = new HashSet<int>();
            foreach (string s in indicesArg.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries))
                targetIndices.Add(int.Parse(s.Trim(), CultureInfo.InvariantCulture));
        }

        Directory.CreateDirectory(outDir);
        string xp3Path = Path.Combine(gameDir, arcName);
        int okCount = 0, failCount = 0;

        using (var fs = new FileStream(xp3Path, FileMode.Open, FileAccess.Read, FileShare.Read, 65536))
        {
            for (int idx = 0; idx < rawEntries.Count; idx++)
            {
                if (targetIndices != null && !targetIndices.Contains(idx)) continue;
                var re = (Dictionary<string, object>)rawEntries[idx];
                string uname = (string)re["name"];
                long origSize = Convert.ToInt64(re["original"]);
                uint expectedAdler = Convert.ToUInt32(re["adler"]);
                uint entryFlags = Convert.ToUInt32(re["flags"]);
                var segs = (ArrayList)re["segments"];

                Dictionary<string, object> hxItem;
                bool inHx = hxByUname.TryGetValue(uname, out hxItem);
                bool isGarbage = inHx && Convert.ToBoolean(hxItem["is_garbage"]);
                if (isGarbage) continue;

                HxEntryDecryptor dec = null;
                string shortHash = uname;
                if (inHx)
                {
                    ulong eid = ulong.Parse(Convert.ToString(hxItem["id"], CultureInfo.InvariantCulture), CultureInfo.InvariantCulture);
                    ulong ekey = ulong.Parse(Convert.ToString(hxItem["key"], CultureInfo.InvariantCulture), CultureInfo.InvariantCulture);
                    string pathHash = (string)hxItem["path_hash"];
                    string fileHash = (string)hxItem["file_hash"];
                    shortHash = pathHash + "__" + fileHash.Substring(0, 16);
                    if (entryFlags != 0)
                        dec = engine.CreateDecryptor(eid, ekey);
                }

                byte[] fullBytes = ReadEntryFull(fs, segs, origSize, dec);
                uint gotAdler = ComputeAdler32(fullBytes, fullBytes.Length);
                bool aok = (gotAdler == expectedAdler);
                if (aok) okCount++; else failCount++;

                var cls = ClassifyHeader(fullBytes, origSize);
                string ext = (string)cls["extGuess"];
                string outFile = Path.Combine(outDir, idx.ToString("D5") + "__" + shortHash + ext);
                File.WriteAllBytes(outFile, fullBytes);
                if (!aok)
                    Console.Error.WriteLine("ADLER MISMATCH in " + arcName + " idx=" + idx);
            }
        }
        Console.WriteLine(string.Format("Extracted {0}: adler_ok={1}, adler_fail={2}", arcName, okCount, failCount));
        return failCount == 0 ? 0 : 2;
    }

    private static int RunProbe(string gameDir, string reportsDir, string extractRoot, string arcFilter)
    {
        var json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue, RecursionLimit = 256 };
        var engine = LoadEngine(json, reportsDir);
        var hxv4Tables = json.Deserialize<Dictionary<string, object>>(File.ReadAllText(Path.Combine(reportsDir, "hxv4_decrypted_tables.json"), Encoding.UTF8));

        string[] allArchives = new[] {
            "data.xp3", "main.xp3", "evimage.xp3", "bgimage.xp3", "fgimage.xp3",
            "scn.xp3", "uipsd.xp3", "patch.xp3", "bgm.xp3", "video.xp3"
        };
        string[] targetArchives = (arcFilter == "ALL")
            ? allArchives
            : arcFilter.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);

        Directory.CreateDirectory(extractRoot);
        var masterSummary = new Dictionary<string, object>();

        foreach (string arcName in targetArchives)
        {
            string xp3Path = Path.Combine(gameDir, arcName);
            var rawEntries = json.Deserialize<ArrayList>(File.ReadAllText(Path.Combine(reportsDir, arcName + ".raw_entries.json"), Encoding.UTF8));
            var hxList = (ArrayList)hxv4Tables[arcName];
            var hxByUname = new Dictionary<string, Dictionary<string, object>>(hxList.Count);
            foreach (Dictionary<string, object> item in hxList)
                hxByUname[(string)item["unicode_name"]] = item;

            string arcOutDir = Path.Combine(extractRoot, Path.GetFileNameWithoutExtension(arcName));
            Directory.CreateDirectory(arcOutDir);

            var probedEntries = new List<Dictionary<string, object>>(rawEntries.Count);
            var kindCounts = new Dictionary<string, int>();
            int adlerChecked = 0, adlerPassed = 0, extractedCount = 0;
            int psbSeen = 0, imgSampleSeen = 0, binSeen = 0;

            using (var fs = new FileStream(xp3Path, FileMode.Open, FileAccess.Read, FileShare.Read, 65536))
            {
                for (int idx = 0; idx < rawEntries.Count; idx++)
                {
                    var re = (Dictionary<string, object>)rawEntries[idx];
                    string uname = (string)re["name"];
                    long origSize = Convert.ToInt64(re["original"]);
                    long packedSize = Convert.ToInt64(re["packed"]);
                    uint expectedAdler = Convert.ToUInt32(re["adler"]);
                    uint entryFlags = Convert.ToUInt32(re["flags"]);
                    var segs = (ArrayList)re["segments"];

                    Dictionary<string, object> hxItem;
                    bool inHx = hxByUname.TryGetValue(uname, out hxItem);
                    bool isGarbage = inHx && Convert.ToBoolean(hxItem["is_garbage"]);

                    var rec = new Dictionary<string, object>();
                    rec["index"] = idx;
                    rec["rawName"] = uname;
                    rec["original"] = origSize;
                    rec["packed"] = packedSize;
                    rec["adler"] = expectedAdler;
                    rec["inHxv4"] = inHx;
                    rec["isGarbage"] = isGarbage;

                    if (isGarbage)
                    {
                        rec["kind"] = "GARBAGE_DUMMY";
                        probedEntries.Add(rec);
                        continue;
                    }

                    HxEntryDecryptor dec = null;
                    string pathHash = "";
                    string fileHash = "";
                    if (inHx)
                    {
                        ulong eid = ulong.Parse(Convert.ToString(hxItem["id"], CultureInfo.InvariantCulture), CultureInfo.InvariantCulture);
                        ulong ekey = ulong.Parse(Convert.ToString(hxItem["key"], CultureInfo.InvariantCulture), CultureInfo.InvariantCulture);
                        pathHash = (string)hxItem["path_hash"];
                        fileHash = (string)hxItem["file_hash"];
                        rec["pathHash"] = pathHash;
                        rec["fileHash"] = fileHash;
                        rec["hxId"] = eid.ToString(CultureInfo.InvariantCulture);
                        if (entryFlags != 0)
                            dec = engine.CreateDecryptor(eid, ekey);
                    }

                    byte[] head = ReadEntryPrefix(fs, segs, 65536, dec);
                    var cls = ClassifyHeader(head, origSize);
                    foreach (var kv in cls) rec[kv.Key] = kv.Value;
                    string kind = (string)cls["kind"];

                    int kc;
                    kindCounts.TryGetValue(kind, out kc);
                    kindCounts[kind] = kc + 1;

                    bool extractFull = ShouldExtractFull(arcName, kind, origSize, psbSeen, binSeen);
                    bool isImg = (kind == "PNG" || kind == "TLG0" || kind == "TLG5" || kind == "TLG6" || kind == "JPEG" || kind == "WEBP");
                    if (!extractFull && isImg && imgSampleSeen < 5 && origSize <= 20 * 1024 * 1024)
                    {
                        extractFull = true;
                        imgSampleSeen++;
                    }
                    bool forceAdlerCheck = (idx <= 10 || idx >= rawEntries.Count - 3) && origSize <= 25 * 1024 * 1024;

                    if (kind == "PSB" || kind == "MDF") psbSeen++;
                    if (kind == "BINARY") binSeen++;

                    if (extractFull || forceAdlerCheck)
                    {
                        byte[] fullBytes = ReadEntryFull(fs, segs, origSize, dec);
                        uint gotAdler = ComputeAdler32(fullBytes, fullBytes.Length);
                        adlerChecked++;
                        bool aok = (gotAdler == expectedAdler);
                        if (aok) adlerPassed++;
                        rec["adlerVerified"] = aok;
                        if (!aok)
                            Console.Error.WriteLine("ADLER MISMATCH in " + arcName + " idx=" + idx + " kind=" + kind);

                        if (extractFull)
                        {
                            string shortHash = string.IsNullOrEmpty(fileHash) ? uname : (pathHash + "__" + fileHash.Substring(0, 16));
                            string ext = (string)cls["extGuess"];
                            string outFile = Path.Combine(arcOutDir, idx.ToString("D5") + "__" + shortHash + ext);
                            File.WriteAllBytes(outFile, fullBytes);
                            rec["extractedFile"] = outFile;
                            extractedCount++;
                        }
                    }

                    probedEntries.Add(rec);
                }
            }

            string probeOutPath = Path.Combine(reportsDir, arcName + ".probed_entries.json");
            File.WriteAllText(probeOutPath, json.Serialize(probedEntries), new UTF8Encoding(false));

            var arcStat = new Dictionary<string, object>
            {
                { "totalRawEntries", rawEntries.Count },
                { "kindCounts", kindCounts },
                { "adlerChecked", adlerChecked },
                { "adlerPassed", adlerPassed },
                { "extractedCount", extractedCount }
            };
            masterSummary[arcName] = arcStat;

            string kindsStr = string.Join(", ", kindCounts.Select(kv => kv.Key + ":" + kv.Value));
            Console.WriteLine(string.Format("{0,-20} raw={1,5} adler={2}/{3} extracted={4,4} kinds=[{5}]",
                arcName, rawEntries.Count, adlerPassed, adlerChecked, extractedCount, kindsStr));
        }

        string sumPath = Path.Combine(reportsDir, "probed_archives_summary.json");
        if (File.Exists(sumPath) && arcFilter != "ALL")
        {
            var prev = json.Deserialize<Dictionary<string, object>>(File.ReadAllText(sumPath, Encoding.UTF8));
            foreach (var kv in masterSummary) prev[kv.Key] = kv.Value;
            masterSummary = prev;
        }
        File.WriteAllText(sumPath, json.Serialize(masterSummary), new UTF8Encoding(false));
        return 0;
    }
}
