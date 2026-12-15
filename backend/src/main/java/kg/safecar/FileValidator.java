package kg.safecar;

import java.io.IOException;
import java.io.InputStream;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

/**
 * Проверяет загруженный файл: не пустой, не больше 10 МБ и действительно картинка.
 * Тип определяем по первым байтам файла (magic bytes), а не по расширению:
 * расширение можно подделать, переименовав virus.exe в photo.jpg.
 */
@Component
public class FileValidator {

    public static final long MAX_SIZE = 10 * 1024 * 1024; // 10 МБ

    public void validate(MultipartFile file) {
        if (file == null || file.isEmpty()) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "Файл не передан");
        }
        if (file.getSize() > MAX_SIZE) {
            throw new ApiException(HttpStatus.PAYLOAD_TOO_LARGE, "Файл больше 10 МБ");
        }
        byte[] header = readHeader(file);
        if (!isJpeg(header) && !isPng(header) && !isWebp(header)) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "Файл не является изображением");
        }
    }

    /** Читает первые 12 байт файла (или меньше, если файл короче). */
    private byte[] readHeader(MultipartFile file) {
        try (InputStream in = file.getInputStream()) {
            return in.readNBytes(12);
        } catch (IOException e) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "Файл не является изображением");
        }
    }

    // JPEG начинается с FF D8 FF
    private boolean isJpeg(byte[] b) {
        return b.length >= 3
                && (b[0] & 0xFF) == 0xFF
                && (b[1] & 0xFF) == 0xD8
                && (b[2] & 0xFF) == 0xFF;
    }

    // PNG начинается с 89 50 4E 47 (0x89 и буквы "PNG")
    private boolean isPng(byte[] b) {
        return b.length >= 4
                && (b[0] & 0xFF) == 0x89
                && b[1] == 'P'
                && b[2] == 'N'
                && b[3] == 'G';
    }

    // WEBP: байты 0..3 = "RIFF", байты 8..11 = "WEBP"
    private boolean isWebp(byte[] b) {
        return b.length >= 12
                && b[0] == 'R' && b[1] == 'I' && b[2] == 'F' && b[3] == 'F'
                && b[8] == 'W' && b[9] == 'E' && b[10] == 'B' && b[11] == 'P';
    }
}
