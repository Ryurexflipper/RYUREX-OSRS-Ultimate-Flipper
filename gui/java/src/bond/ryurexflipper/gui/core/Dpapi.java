package bond.ryurexflipper.gui.core;

import com.sun.jna.platform.win32.Crypt32Util;
import com.sun.jna.platform.win32.WinCrypt;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

/** Windows DPAPI: what one Windows user encrypts, only that user can read. */
final class Dpapi implements Account.Vault {
    private static final byte[] ENTROPY = "RyurexFlipperJava/account/v1".getBytes(StandardCharsets.US_ASCII);

    @Override
    public byte[] protect(byte[] plain) throws IOException {
        try {
            return Crypt32Util.cryptProtectData(plain, ENTROPY, WinCrypt.CRYPTPROTECT_UI_FORBIDDEN, "", null);
        } catch (Exception | LinkageError e) {  // LinkageError: not Windows, or the native library cannot load
            throw new IOException("Windows encryption is not available.", e);
        }
    }

    @Override
    public byte[] unprotect(byte[] secret) throws IOException {
        try {
            return Crypt32Util.cryptUnprotectData(secret, ENTROPY, WinCrypt.CRYPTPROTECT_UI_FORBIDDEN, null);
        } catch (Exception | LinkageError e) {
            throw new IOException("The saved key cannot be decrypted by this Windows user.", e);
        }
    }
}
