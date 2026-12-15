package kg.safecar;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

import com.fasterxml.jackson.databind.JsonNode;

/**
 * Все эндпоинты API для фронтенда.
 */
@RestController
@RequestMapping("/api")
public class ApiController {

    // Ответы API. Record — короткая запись неизменяемого класса с полями.
    public record HealthResponse(String status, String ml) { }
    public record Match(String listingId, int distance) { }
    public record PhotoCheckResponse(String phash, boolean duplicate, List<Match> matches) { }
    public record PhotoRegisterResponse(String phash, String listingId) { }

    private final FileValidator fileValidator;
    private final MlClient mlClient;
    private final PhotoRepository photoRepository;
    private final int threshold;

    public ApiController(FileValidator fileValidator,
                         MlClient mlClient,
                         PhotoRepository photoRepository,
                         @Value("${phash.threshold}") int threshold) {
        this.fileValidator = fileValidator;
        this.mlClient = mlClient;
        this.photoRepository = photoRepository;
        this.threshold = threshold;
    }

    // 1. Проверка, что бэкенд и ML-сервис живы
    @GetMapping("/health")
    public HealthResponse health() {
        String ml;
        try {
            mlClient.health();
            ml = "ok";
        } catch (Exception e) {
            ml = "down";
        }
        return new HealthResponse("ok", ml);
    }

    // 2. Поиск номеров на фото — ответ ML отдаём как есть
    @PostMapping("/detect")
    public JsonNode detect(@RequestParam(value = "file", required = false) MultipartFile file) {
        fileValidator.validate(file);
        return mlClient.detect(readBytes(file), filenameOf(file));
    }

    // 3. Оценка риска объявления — JSON пересылаем в ML и отдаём ответ как есть
    @PostMapping("/assess")
    public JsonNode assess(@RequestBody JsonNode request) {
        return mlClient.assess(request);
    }

    // 4. Проверка: встречалось ли похожее фото в других объявлениях
    @PostMapping("/photo-check")
    public PhotoCheckResponse photoCheck(@RequestParam(value = "file", required = false) MultipartFile file) {
        fileValidator.validate(file);
        String phash = getPhash(file);

        List<Match> matches = new ArrayList<>();
        for (PhotoRepository.Photo saved : photoRepository.findAll()) {
            int distance = hammingDistance(phash, saved.phash());
            if (distance <= threshold) {
                matches.add(new Match(saved.listingId(), distance));
            }
        }
        return new PhotoCheckResponse(phash, !matches.isEmpty(), matches);
    }

    // 5. Сохранение хэша фото для объявления
    @PostMapping("/photo-register")
    public PhotoRegisterResponse photoRegister(
            @RequestParam(value = "file", required = false) MultipartFile file,
            @RequestParam(value = "listingId", required = false) String listingId) {
        fileValidator.validate(file);
        if (listingId == null || listingId.isBlank()) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "listingId не передан");
        }
        String phash = getPhash(file);
        photoRepository.save(listingId, phash);
        return new PhotoRegisterResponse(phash, listingId);
    }

    /**
     * Расстояние Хэмминга — сколько битов различается у двух 64-битных хэшей.
     * XOR оставляет единицы только там, где биты разные, bitCount их считает.
     * 0 — одинаковые фото, чем больше — тем сильнее отличаются.
     */
    static int hammingDistance(String a, String b) {
        return Long.bitCount(Long.parseUnsignedLong(a, 16) ^ Long.parseUnsignedLong(b, 16));
    }

    /** Получает perceptual hash фото у ML-сервиса и проверяет его формат (16 hex-символов). */
    private String getPhash(MultipartFile file) {
        JsonNode response = mlClient.hash(readBytes(file), filenameOf(file));
        JsonNode phash = response == null ? null : response.get("phash");
        if (phash == null || !phash.asText().matches("[0-9a-fA-F]{16}")) {
            throw new ApiException(HttpStatus.BAD_GATEWAY, "Сервис распознавания недоступен");
        }
        return phash.asText().toLowerCase();
    }

    private byte[] readBytes(MultipartFile file) {
        try {
            return file.getBytes();
        } catch (IOException e) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "Файл не передан");
        }
    }

    private String filenameOf(MultipartFile file) {
        String name = file.getOriginalFilename();
        return (name == null || name.isBlank()) ? "photo" : name;
    }
}
