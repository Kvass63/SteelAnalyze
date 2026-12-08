using System.Security.Cryptography;
using System.Text;

namespace SteelAnalyze.Auth
{
    public class LoginEncryption
    {
        private readonly RSA _rsa = RSA.Create(2048);

        public LoginEncryption(IConfiguration configuration)
        {
            var privateKey = configuration["Rsa:PrivateKey"];
            if (!string.IsNullOrEmpty(privateKey))
                _rsa.ImportFromPem(privateKey);
        }

        public string GetPublicKey() =>
            Convert.ToBase64String(_rsa.ExportSubjectPublicKeyInfo());

        public string? Decrypt(string encryptedPassword)
        {
            try
            {
                var bytes = Convert.FromBase64String(encryptedPassword);
                var decrypted = _rsa.Decrypt(bytes, RSAEncryptionPadding.OaepSHA256);
                return Encoding.UTF8.GetString(decrypted);
            }
            catch (FormatException)
            {
                return null;
            }
            catch (CryptographicException)
            {
                return null;
            }
        }
    }
}
