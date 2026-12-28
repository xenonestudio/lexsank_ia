<?php
declare(strict_types=1);
// LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
// Creado: 2026-12-28 | Editado: 2026-12-28

namespace LexaiMirror;

final class Security
{
    /** @var array<int, string> */
    public const VALID_SCOPES = ['private', 'family', 'partner', 'work', 'public_sales'];

    public static function getAuthorizationHeader(): string
    {
        $candidates = [
            $_SERVER['HTTP_AUTHORIZATION'] ?? '',
            $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? '',
        ];
        foreach ($candidates as $h) {
            if (is_string($h) && $h !== '') {
                return trim($h);
            }
        }
        return '';
    }

    public static function verifyBearer(string $expectedToken): bool
    {
        if ($expectedToken === '') {
            return false;
        }
        $header = self::getAuthorizationHeader();
        if (stripos($header, 'Bearer ') !== 0) {
            return false;
        }
        $provided = trim(substr($header, 7));
        if ($provided === '') {
            return false;
        }
        return hash_equals($expectedToken, $provided);
    }

    /** @param array<int, string> $allowedTokens */
    public static function verifyAnyBearer(array $allowedTokens): bool
    {
        foreach ($allowedTokens as $token) {
            if (self::verifyBearer($token)) {
                return true;
            }
        }
        return false;
    }

    public static function isValidScope(string $scope): bool
    {
        return in_array($scope, self::VALID_SCOPES, true);
    }
}
