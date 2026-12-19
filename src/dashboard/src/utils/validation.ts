import type { ValidationError } from '@/types';

export interface ValidationRule<T> {
  validate: (value: T) => boolean;
  message: string;
}

export interface FieldValidation<T> {
  [field: string]: ValidationRule<T>[];
}

export function required<T>(): ValidationRule<T> {
  return {
    validate: (value: T) => {
      if (value === null || value === undefined) return false;
      if (typeof value === 'string') return value.trim().length > 0;
      if (Array.isArray(value)) return value.length > 0;
      return true;
    },
    message: 'This field is required',
  };
}

export function minLength(min: number): ValidationRule<string> {
  return {
    validate: (value: string) => value.length >= min,
    message: `Must be at least ${min} characters`,
  };
}

export function maxLength(max: number): ValidationRule<string> {
  return {
    validate: (value: string) => value.length <= max,
    message: `Must be no more than ${max} characters`,
  };
}

export function pattern(regex: RegExp, message: string): ValidationRule<string> {
  return {
    validate: (value: string) => regex.test(value),
    message,
  };
}

export function email(): ValidationRule<string> {
  return pattern(
    /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
    'Please enter a valid email address'
  );
}

export function phone(): ValidationRule<string> {
  return pattern(
    /^\+?[1-9]\d{1,14}$/,
    'Please enter a valid phone number'
  );
}

export function url(): ValidationRule<string> {
  return pattern(
    /^https?:\/\/.+/,
    'Please enter a valid URL'
  );
}

export function numeric(): ValidationRule<string> {
  return pattern(
    /^\d+$/,
    'Must be a number'
  );
}

export function min(min: number): ValidationRule<number> {
  return {
    validate: (value: number) => value >= min,
    message: `Must be at least ${min}`,
  };
}

export function max(max: number): ValidationRule<number> {
  return {
    validate: (value: number) => value <= max,
    message: `Must be no more than ${max}`,
  };
}

export function oneOf<T>(values: T[]): ValidationRule<T> {
  return {
    validate: (value: T) => values.includes(value),
    message: `Must be one of: ${values.join(', ')}`,
  };
}

export function matches(field: string, getValue: (field: string) => unknown): ValidationRule<unknown> {
  return {
    validate: (value: unknown) => value === getValue(field),
    message: `Must match ${field}`,
  };
}

export function custom<T>(validator: (value: T) => boolean, message: string): ValidationRule<T> {
  return { validate: validator, message };
}

export function validateField<T>(value: T, rules: ValidationRule<T>[]): ValidationError[] {
  const errors: ValidationError[] = [];
  for (const rule of rules) {
    if (!rule.validate(value)) {
      errors.push({
        field: '',
        message: rule.message,
        code: 'VALIDATION_ERROR',
      });
    }
  }
  return errors;
}

export function validateForm<T extends Record<string, unknown>>(
  data: T,
  validations: FieldValidation<unknown>
): { isValid: boolean; errors: Record<string, string[]> } {
  const errors: Record<string, string[]> = {};
  let isValid = true;

  for (const [field, rules] of Object.entries(validations)) {
    const fieldErrors = validateField(data[field], rules);
    if (fieldErrors.length > 0) {
      isValid = false;
      errors[field] = fieldErrors.map(e => e.message);
    }
  }

  return { isValid, errors };
}

export function createValidator<T extends Record<string, unknown>>(validations: FieldValidation<unknown>) {
  return (data: T) => validateForm(data, validations);
}

// Common validation schemas
export const loginValidation = {
  email: [required(), email()],
  password: [required(), minLength(8)],
};

export const registerValidation = {
  name: [required(), minLength(2), maxLength(100)],
  email: [required(), email()],
  password: [required(), minLength(8), pattern(/[A-Z]/, 'Must contain at least one uppercase letter'), pattern(/[a-z]/, 'Must contain at least one lowercase letter'), pattern(/[0-9]/, 'Must contain at least one number')],
  confirmPassword: [required(), matches('password', (field) => ({} as any)[field])],
};

export const contactValidation = {
  phoneNumber: [required(), phone()],
  name: [maxLength(100)],
  email: [email()],
};

export const chatValidation = {
  name: [maxLength(100)],
  participantIds: [required(), custom((val: unknown) => Array.isArray(val) && val.length > 0, 'At least one participant required')],
};

export const messageValidation = {
  chatId: [required()],
  content: [required()],
};

export const connectorValidation = {
  name: [required(), minLength(2), maxLength(100)],
  type: [required()],
};

export const webhookValidation = {
  name: [required(), minLength(2), maxLength(100)],
  url: [required(), url()],
  events: [required(), custom((val: unknown) => Array.isArray(val) && val.length > 0, 'At least one event required')],
};

export const apiKeyValidation = {
  name: [required(), minLength(2), maxLength(100)],
  permissions: [required(), custom((val: unknown) => Array.isArray(val) && val.length > 0, 'At least one permission required')],
};

export const userValidation = {
  email: [required(), email()],
  name: [required(), minLength(2), maxLength(100)],
  role: [required()],
};

export const tenantValidation = {
  name: [required(), minLength(2), maxLength(100)],
  slug: [required(), minLength(2), maxLength(50), pattern(/^[a-z0-9-]+$/, 'Slug can only contain lowercase letters, numbers, and hyphens')],
};

export const roleValidation = {
  name: [required(), minLength(2), maxLength(50)],
  description: [maxLength(500)],
  permissions: [required(), custom((val: unknown) => Array.isArray(val) && val.length > 0, 'At least one permission required')],
};