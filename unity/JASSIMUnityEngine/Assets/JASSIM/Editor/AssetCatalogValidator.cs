using System;
using System.IO;
using System.Security.Cryptography;
using UnityEditor;
using UnityEngine;

namespace Jassim.Editor
{
    [Serializable]
    internal sealed class AssetCatalog
    {
        public int schemaVersion = 1;
        public AssetEntry[] assets = Array.Empty<AssetEntry>();
    }

    [Serializable]
    internal sealed class AssetEntry
    {
        public string id;
        public string category;
        public string file;
        public string license;
        public string attribution;
        public string sha256;
    }

    /// <summary>
    /// Validates a curated GLB catalog before assets are used by generated scenes.
    /// glTFast handles the actual .glb/.gltf import through Unity's Asset Database.
    /// </summary>
    public static class AssetCatalogValidator
    {
        private const string CatalogPath = "Assets/JASSIM/AssetCatalog/catalog.json";
        private const string AssetRoot = "Assets/JASSIM/AssetCatalog/Models";
        private const long MaxModelBytes = 100L * 1024L * 1024L;

        [MenuItem("JASSIM/Assets/Validate GLB Catalog")]
        public static void ValidateFromMenu()
        {
            try
            {
                int count = ValidateCatalog();
                Debug.Log("JASSIM_ASSET_CATALOG_OK: " + count + " GLB assets validated.");
            }
            catch (Exception exception)
            {
                Debug.LogError("JASSIM_ASSET_CATALOG_FAILED: " + exception.Message);
                throw;
            }
        }

        public static int ValidateCatalog()
        {
            if (!File.Exists(CatalogPath))
                throw new FileNotFoundException("Asset catalog is missing.", CatalogPath);

            AssetCatalog catalog = JsonUtility.FromJson<AssetCatalog>(File.ReadAllText(CatalogPath));
            if (catalog == null || catalog.schemaVersion != 1 || catalog.assets == null)
                throw new InvalidDataException("Unsupported or malformed catalog schema.");

            var ids = new System.Collections.Generic.HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var paths = new System.Collections.Generic.HashSet<string>(StringComparer.OrdinalIgnoreCase);

            foreach (AssetEntry entry in catalog.assets)
            {
                if (entry == null || !IsSafeToken(entry.id) || !ids.Add(entry.id))
                    throw new InvalidDataException("Asset IDs must be safe, non-empty and unique.");
                if (!IsSafeToken(entry.category))
                    throw new InvalidDataException("Asset category is missing or invalid: " + entry.id);
                if (string.IsNullOrWhiteSpace(entry.license) || string.IsNullOrWhiteSpace(entry.attribution))
                    throw new InvalidDataException("Every asset must declare license and attribution: " + entry.id);
                if (string.IsNullOrWhiteSpace(entry.file) || entry.file.Contains("..") ||
                    Path.IsPathRooted(entry.file) || entry.file.IndexOf(':') >= 0 ||
                    !entry.file.EndsWith(".glb", StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("Asset path must be a relative .glb path: " + entry.id);

                string normalized = entry.file.Replace('\\', '/');
                if (!paths.Add(normalized))
                    throw new InvalidDataException("Duplicate asset path: " + normalized);

                string fullPath = Path.GetFullPath(Path.Combine(AssetRoot, normalized));
                string rootPath = Path.GetFullPath(AssetRoot) + Path.DirectorySeparatorChar;
                if (!fullPath.StartsWith(rootPath, StringComparison.Ordinal))
                    throw new InvalidDataException("Asset path escapes the catalog directory.");

                var info = new FileInfo(fullPath);
                if (!info.Exists || info.Length < 20 || info.Length > MaxModelBytes)
                    throw new InvalidDataException("GLB missing, too small, or over 100 MB: " + entry.id);

                using (var stream = File.OpenRead(fullPath))
                using (var reader = new BinaryReader(stream))
                {
                    uint magic = reader.ReadUInt32();
                    uint version = reader.ReadUInt32();
                    uint declaredLength = reader.ReadUInt32();
                    if (magic != 0x46546C67 || version != 2 || declaredLength != info.Length)
                        throw new InvalidDataException("Invalid GLB 2.0 header or declared length: " + entry.id);
                }

                if (!string.IsNullOrEmpty(entry.sha256))
                {
                    if (!IsSha256(entry.sha256))
                        throw new InvalidDataException("sha256 must be 64 hexadecimal characters: " + entry.id);

                    string actualDigest;
                    using (var stream = File.OpenRead(fullPath))
                    using (var sha256 = SHA256.Create())
                    {
                        byte[] digest = sha256.ComputeHash(stream);
                        actualDigest = BitConverter.ToString(digest).Replace("-", "").ToLowerInvariant();
                    }

                    if (!string.Equals(actualDigest, entry.sha256, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("GLB SHA-256 mismatch: " + entry.id);
                }
            }

            AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
            return catalog.assets.Length;
        }

        private static bool IsSafeToken(string value)
        {
            if (string.IsNullOrWhiteSpace(value) || value.Length > 64)
                return false;
            foreach (char c in value)
                if (!(char.IsLetterOrDigit(c) || c == '-' || c == '_' ))
                    return false;
            return true;
        }

        private static bool IsSha256(string value)
        {
            if (value.Length != 64) return false;
            foreach (char c in value)
                if (!Uri.IsHexDigit(c)) return false;
            return true;
        }
    }
}
