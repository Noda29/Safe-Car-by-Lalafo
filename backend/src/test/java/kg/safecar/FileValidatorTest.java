package kg.safecar;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;

class FileValidatorTest {

    private final FileValidator validator = new FileValidator();

    private MockMultipartFile file(String name, byte[] content) {
        return new MockMultipartFile("file", name, "application/octet-stream", content);
    }

    @Test
    void acceptsJpegPngWebp() {
        byte[] jpeg = {(byte) 0xFF, (byte) 0xD8, (byte) 0xFF, 0x00};
        byte[] png = {(byte) 0x89, 'P', 'N', 'G', 0x0D, 0x0A};
        byte[] webp = {'R', 'I', 'F', 'F', 0, 0, 0, 0, 'W', 'E', 'B', 'P'};
        assertDoesNotThrow(() -> validator.validate(file("a.jpg", jpeg)));
        assertDoesNotThrow(() -> validator.validate(file("a.png", png)));
        assertDoesNotThrow(() -> validator.validate(file("a.webp", webp)));
    }

    @Test
    void rejectsFakeExtension() {
        // расширение .jpg, но внутри текст — должен быть отказ
        ApiException e = assertThrows(ApiException.class,
                () -> validator.validate(file("virus.jpg", "hello world".getBytes())));
        assertEquals(400, e.getStatus().value());
        assertEquals("Файл не является изображением", e.getMessage());
    }

    @Test
    void rejectsEmptyFile() {
        ApiException e = assertThrows(ApiException.class, () -> validator.validate(file("a.jpg", new byte[0])));
        assertEquals(400, e.getStatus().value());
        assertEquals("Файл не передан", e.getMessage());
    }

    @Test
    void rejectsTooLargeFile() {
        byte[] big = new byte[(int) FileValidator.MAX_SIZE + 1];
        big[0] = (byte) 0xFF;
        big[1] = (byte) 0xD8;
        big[2] = (byte) 0xFF;
        ApiException e = assertThrows(ApiException.class, () -> validator.validate(file("a.jpg", big)));
        assertEquals(413, e.getStatus().value());
    }

    @Test
    void hammingDistance() {
        assertEquals(0, ApiController.hammingDistance("ffffffffffffffff", "ffffffffffffffff"));
        assertEquals(64, ApiController.hammingDistance("ffffffffffffffff", "0000000000000000"));
        assertEquals(4, ApiController.hammingDistance("000000000000000f", "0000000000000000"));
    }
}
