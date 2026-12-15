//go:build ee

package service

import (
	"context"

	mpreconciler "ragflow/extensions/model-platform/backend/reconciler"

	"gorm.io/gorm"
)

// recordTenantPermissionChangeEE handles permission audit events and tenant member lifecycle hooks.
func recordTenantPermissionChangeEE(ctx context.Context, tx *gorm.DB, tenantID, eventType, targetType, targetID, resourceType, resourceID, actionType string, beforePermission, afterPermission int32, beforeData, afterData interface{}) error {
	if eventType == "tenant.member.joined" && targetType == "user" && targetID != "" && tenantID != "" {
		_, err := mpreconciler.NewDefaultsManager().InitializeMemberFromOwner(ctx, tx, tenantID, targetID)
		return err
	}
	return nil
}
